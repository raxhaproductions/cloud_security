"""Open-source LLM (via Ollama) used to polish replies, read details and answer questions.

Every method returns None / the original text when the LLM is disabled or
unreachable, so the bot keeps working without it.
"""
import json
import logging
import re
import time

import requests

log = logging.getLogger(__name__)

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class OllamaLLM:
    def __init__(self, url: str, model: str, business_name: str, business_info: str = "",
                 enabled: bool = True, timeout: int = 60):
        self.url = url.rstrip("/")
        self.model = model
        self.business_name = business_name
        self.business_info = business_info
        self.enabled = enabled
        self.timeout = timeout
        self._down_until = 0.0  # skip calls for a while after a failure

    # ---------- low level ----------
    def chat(self, messages, json_mode=False, temperature=0.3):
        if not self.enabled or time.time() < self._down_until:
            return None
        body = {"model": self.model, "messages": messages, "stream": False,
                "options": {"temperature": temperature}}
        if json_mode:
            body["format"] = "json"
        try:
            r = requests.post(f"{self.url}/api/chat", json=body, timeout=self.timeout)
            r.raise_for_status()
            text = r.json()["message"]["content"]
        except Exception as exc:  # network, timeout, bad model name...
            log.warning("LLM unavailable (%s); using plain replies for 60s.", exc)
            self._down_until = time.time() + 60
            return None
        return _THINK.sub("", text).strip()

    def is_up(self) -> bool:
        try:
            r = requests.get(f"{self.url}/api/tags", timeout=5)
            return r.ok
        except requests.RequestException:
            return False

    # ---------- tasks ----------
    def polish(self, draft: str, customer_text: str = "") -> str:
        system = (
            f"You write WhatsApp replies for {self.business_name}, an automobile business in Pakistan. "
            "Rewrite the DRAFT so it is warm, polite, professional and short. Rules:\n"
            "- Keep every fact, number, name, example and question from the draft.\n"
            "- Do NOT add new information, prices, offers or promises.\n"
            "- Reply in the same language and script as the CUSTOMER MESSAGE "
            "(English, Urdu script, or Roman Urdu). If unsure, use English.\n"
            "- At most one emoji. Output ONLY the final message, no quotes or notes."
        )
        user = f"CUSTOMER MESSAGE:\n{customer_text or '(none)'}\n\nDRAFT:\n{draft}"
        out = self.chat([{"role": "system", "content": system}, {"role": "user", "content": user}])
        if not out or len(out) > 3 * len(draft) + 300:
            return draft
        return out.strip().strip('"')

    def extract(self, kind: str, text: str):
        """Extract 'name' or 'city' from free text. Only accepts words the customer wrote."""
        system = (
            f"Extract the customer's {kind} from the message. Messages may be English, Urdu or "
            f'Roman Urdu. Reply as JSON: {{"value": "..."}} or {{"value": null}} if there is none.'
        )
        out = self.chat([{"role": "system", "content": system}, {"role": "user", "content": text}],
                        json_mode=True, temperature=0)
        value = _json_value(out)
        if not isinstance(value, str) or not value.strip():
            return None
        lowered = text.lower()
        if not all(word.lower() in lowered for word in value.split()):
            return None  # the model invented something
        return value.strip()

    def classify_interest(self, text: str, options: dict):
        menu = "\n".join(f"{k}: {v}" for k, v in options.items())
        system = (
            "A customer of a vehicle dealership replied to this menu:\n" + menu +
            '\nWhich option number fits best? Reply as JSON: {"value": "<number>"} '
            'or {"value": null} if none fits.'
        )
        out = self.chat([{"role": "system", "content": system}, {"role": "user", "content": text}],
                        json_mode=True, temperature=0)
        value = _json_value(out)
        return str(value) if str(value) in options else None

    def answer(self, question: str, customer: dict, history: list):
        system = (
            f"You are the WhatsApp assistant of {self.business_name}, an automobile business. "
            "Answer the customer briefly and politely in the same language and script they use "
            "(English, Urdu or Roman Urdu).\n"
            "Use ONLY the business information below. If the answer is not there "
            "(for example exact prices, stock or availability that is not listed), say a team "
            "member will confirm shortly. Never invent prices, stock, discounts or promises.\n\n"
            f"BUSINESS INFORMATION:\n{self.business_info or '(not provided)'}\n\n"
            f"CUSTOMER: {json.dumps(customer, ensure_ascii=False)}"
        )
        messages = [{"role": "system", "content": system}]
        for turn in history[-6:]:
            messages.append({"role": turn["role"], "content": turn["text"]})
        messages.append({"role": "user", "content": question})
        return self.chat(messages, temperature=0.4)


def _json_value(out):
    if not out:
        return None
    try:
        return json.loads(out).get("value")
    except (ValueError, AttributeError):
        return None
