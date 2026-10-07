"""The conversation flow: collect customer details step by step, then answer questions.

Flow:  NEW -> ASK_NAME -> ASK_CNIC -> ASK_CITY -> ASK_INTEREST -> ASK_DETAILS -> DONE
Every step is written to Excel straight away, so half-finished leads are kept too.

To change wording, edit the TEXT dictionary. To add a step, add a state and a
handler method named _on_<state>.
"""
import re
from dataclasses import dataclass

from .validators import clean_city, clean_name, normalize_cnic, normalize_phone

INTERESTS = {
    "1": "Buy a vehicle",
    "2": "Sell a vehicle",
    "3": "Service / Repair",
    "4": "Spare parts",
    "5": "Other",
}

INTEREST_KEYWORDS = {
    "1": ["buy", "purchase", "khareed", "kharid", "lena", "leni", "chahiye"],
    "2": ["sell", "bech", "baich", "farokht"],
    "3": ["service", "repair", "mechanic", "theek", "tuning", "oil change", "kharab"],
    "4": ["part", "parts", "spare", "purza"],
}

DETAIL_QUESTIONS = {
    "1": "Which vehicle are you looking for? Please share make, model, year and your budget.",
    "2": "Please share your vehicle's make, model, year, mileage and expected price.",
    "3": "Please describe the problem and your vehicle's make and model.",
    "4": "Which part do you need, and for which vehicle (make, model, year)?",
    "5": "Please tell us how we can help you.",
}

TEXT = {
    "welcome": "Assalam-o-Alaikum! Welcome to {business}. I am the virtual assistant and will "
               "take a few details so our team can help you quickly. What is your full name?",
    "ask_name_again": "Sorry, I could not catch your name. Please type your full name.",
    "ask_cnic": "Thank you, {name}. Please share your CNIC number (13 digits, e.g. "
                "35202-1234567-1). Type 'skip' if you prefer not to share it.",
    "bad_cnic": "That does not look like a valid CNIC. It should have 13 digits, e.g. "
                "35202-1234567-1. Please try again or type 'skip'.",
    "ask_city": "Which city are you in?",
    "ask_city_again": "Please type just your city name, e.g. Lahore.",
    "menu": "How can we help you? Reply with a number:\n"
            + "\n".join(f"{k}. {v}" for k, v in INTERESTS.items()),
    "saved": "Thank you, {name}! Your details have been saved and our team will contact you "
             "soon on this number.",
    "fallback": "Thank you for your message. Our team will get back to you shortly.",
    "handoff": "Sure, a member of our team will reply to you here shortly.",
    "media": "Sorry, I can only read text messages. Please type your message.",
}

HANDOFF = re.compile(r"\b(agent|human|real person|representative|owner|manager|call me|"
                     r"baat karni|baat karwa|banda|insaan)\b", re.IGNORECASE)
RESTART = re.compile(r"^\s*(restart|start over|update my details|update details|reset)\s*$",
                     re.IGNORECASE)
SKIP = re.compile(r"^\s*(skip|no|nahi|nahin|nhi|later|baad mein)\s*[.!]*$", re.IGNORECASE)

ADMIN_HELP = (
    "Admin commands:\n"
    "/reply <number> <message> - send a message to a customer\n"
    "/pause <number> - stop the bot for that customer (you reply yourself)\n"
    "/resume <number> - let the bot reply again\n"
    "/info <number> - show saved details\n"
    "/help - this list"
)


@dataclass
class Outgoing:
    to: str
    text: str


class ConversationEngine:
    def __init__(self, settings, sessions, store, llm):
        self.settings = settings
        self.sessions = sessions
        self.store = store
        self.llm = llm

    # ---------- entry point ----------
    def handle(self, phone: str, text: str, profile_name: str = "", kind: str = "text") -> list:
        text = (text or "").strip()
        if phone in self.settings.admin_numbers and text.startswith("/"):
            return self._admin(phone, text)

        s = self.sessions.get(phone)
        if s.paused:
            if text:
                self.store.upsert_customer(phone, last_message=text)
            return []  # a human is handling this chat
        if not text:
            return [self._say(phone, TEXT["media"], text)] if kind != "reaction" else []

        if profile_name and "profile_name" not in s.data:
            s.data["profile_name"] = profile_name

        if HANDOFF.search(text):
            s.paused = True
            self.sessions.save(s)
            self.store.upsert_customer(phone, status="Wants human reply", last_message=text)
            out = [self._say(phone, TEXT["handoff"], text)]
            return out + self._notify(f"Customer {phone} ({s.data.get('name', 'unknown')}) "
                                      f"asked for a human:\n\"{text}\"\nReply with /reply {phone} ...")

        if RESTART.match(text) and s.state == "DONE":
            s.state = "ASK_NAME"
            self.sessions.save(s)
            return [self._say(phone, "Sure, let's update your details. What is your full name?", text)]

        handler = getattr(self, f"_on_{s.state.lower()}")
        replies = handler(s, text)
        self.sessions.save(s)
        return replies

    # ---------- steps ----------
    def _on_new(self, s, text):
        s.data["first_message"] = text
        s.state = "ASK_NAME"
        self.store.upsert_customer(s.phone, status="Registering", last_message=text)
        return [self._say(s.phone, TEXT["welcome"].format(business=self.settings.business_name), text)]

    def _on_ask_name(self, s, text):
        name = self._extract("name", text, clean_name)
        if not name:
            return [self._say(s.phone, TEXT["ask_name_again"], text)]
        s.data["name"] = name
        s.data["tries"] = 0
        s.state = "ASK_CNIC"
        self.store.upsert_customer(s.phone, name=name, last_message=text)
        return [self._say(s.phone, TEXT["ask_cnic"].format(name=name), text)]

    def _on_ask_cnic(self, s, text):
        cnic = normalize_cnic(text)
        if not cnic and not SKIP.match(text):
            s.data["tries"] = s.data.get("tries", 0) + 1
            if s.data["tries"] < 3:
                return [self._say(s.phone, TEXT["bad_cnic"], text)]
        s.data["cnic"] = cnic or "Not provided"
        s.state = "ASK_CITY"
        self.store.upsert_customer(s.phone, cnic=s.data["cnic"], last_message=text)
        return [self._say(s.phone, TEXT["ask_city"], text)]

    def _on_ask_city(self, s, text):
        city = self._extract("city", text, clean_city)
        if not city:
            return [self._say(s.phone, TEXT["ask_city_again"], text)]
        s.data["city"] = city
        s.state = "ASK_INTEREST"
        self.store.upsert_customer(s.phone, city=city, last_message=text)
        return [Outgoing(s.phone, TEXT["menu"])]  # not polished: keep the numbers intact

    def _on_ask_interest(self, s, text):
        option = self._interest_option(text)
        if not option:
            return [Outgoing(s.phone, "Please reply with a number from 1 to 5.\n\n" + TEXT["menu"])]
        s.data["interest"] = INTERESTS[option]
        s.state = "ASK_DETAILS"
        self.store.upsert_customer(s.phone, interest=INTERESTS[option], last_message=text)
        return [self._say(s.phone, DETAIL_QUESTIONS[option], text)]

    def _on_ask_details(self, s, text):
        s.data["details"] = text
        s.state = "DONE"
        self.store.upsert_customer(s.phone, details=text, status="New lead", last_message=text)
        replies = [self._say(s.phone, TEXT["saved"].format(name=s.data["name"]), text)]
        answer = self.llm.answer(text, self._profile(s), [])
        if answer:
            replies.append(Outgoing(s.phone, answer))
            self._remember(s, text, answer)
        summary = (f"New lead from WhatsApp:\nName: {s.data['name']}\nPhone: {s.phone}\n"
                   f"CNIC: {s.data.get('cnic')}\nCity: {s.data.get('city')}\n"
                   f"Interest: {s.data.get('interest')}\nDetails: {text}")
        return replies + self._notify(summary)

    def _on_done(self, s, text):
        answer = self.llm.answer(text, self._profile(s), s.data.get("history", []))
        if answer:
            self.store.upsert_customer(s.phone, last_message=text)
            self._remember(s, text, answer)
            return [Outgoing(s.phone, answer)]
        self.store.upsert_customer(s.phone, last_message=text, status="Pending reply")
        return [self._say(s.phone, TEXT["fallback"], text)]

    # ---------- admin ----------
    def _admin(self, admin, text):
        parts = text.split(maxsplit=2)
        cmd = parts[0].lower()
        target = normalize_phone(parts[1]) if len(parts) > 1 else ""
        if cmd in ("/pause", "/resume") and target:
            s = self.sessions.get(target)
            s.paused = cmd == "/pause"
            self.sessions.save(s)
            status = "Handled by staff" if s.paused else "Bot active"
            self.store.upsert_customer(target, status=status)
            return [Outgoing(admin, f"{status} for {target}.")]
        if cmd == "/reply" and len(parts) == 3:
            s = self.sessions.get(target)
            s.paused = True  # staff took over; /resume to hand back to the bot
            self.sessions.save(s)
            self.store.upsert_customer(target, status="Replied by staff")
            return [Outgoing(target, parts[2]),
                    Outgoing(admin, f"Sent to {target}. Bot paused for this chat; "
                                    f"send /resume {target} to turn it back on.")]
        if cmd == "/info" and target:
            row = self.store.find_customer(target)
            if not row:
                return [Outgoing(admin, f"No customer saved with number {target}.")]
            lines = [f"{k}: {v}" for k, v in row.items() if v not in (None, "")]
            return [Outgoing(admin, "\n".join(lines))]
        return [Outgoing(admin, ADMIN_HELP)]

    # ---------- helpers ----------
    def _say(self, phone, draft, customer_text):
        return Outgoing(phone, self.llm.polish(draft, customer_text))

    def _extract(self, kind, text, cleaner):
        value = self.llm.extract(kind, text)
        return cleaner(value) if value else cleaner(text)

    def _interest_option(self, text):
        m = re.match(r"\s*([1-5])\s*[.)]?\s*$", text)
        if m:
            return m.group(1)
        low = text.lower()
        for option, words in INTEREST_KEYWORDS.items():
            if any(w in low for w in words):
                return option
        return self.llm.classify_interest(text, INTERESTS)

    def _notify(self, text):
        if not self.settings.notify_admins:
            return []
        return [Outgoing(a, text) for a in self.settings.admin_numbers]

    @staticmethod
    def _profile(s):
        keys = ("name", "city", "interest", "details")
        return {k: s.data[k] for k in keys if k in s.data}

    @staticmethod
    def _remember(s, question, answer):
        history = s.data.setdefault("history", [])
        history += [{"role": "user", "text": question}, {"role": "assistant", "text": answer}]
        del history[:-10]
