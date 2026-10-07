"""WhatsApp Cloud API: parse incoming webhooks and send text messages."""
import hashlib
import hmac
import logging
from dataclasses import dataclass

import requests

log = logging.getLogger(__name__)


@dataclass
class Incoming:
    msg_id: str
    phone: str
    text: str          # empty for media we cannot read
    profile_name: str = ""
    kind: str = "text"


def verify_signature(app_secret: str, raw_body: bytes, header: str) -> bool:
    if not app_secret:
        return True  # not configured; see README
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[7:])


def parse_webhook(payload: dict) -> list:
    messages = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name", "")
                     for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                kind = m.get("type", "")
                text = ""
                if kind == "text":
                    text = m.get("text", {}).get("body", "")
                elif kind == "button":
                    text = m.get("button", {}).get("text", "")
                elif kind == "interactive":
                    inter = m.get("interactive", {})
                    reply = inter.get("button_reply") or inter.get("list_reply") or {}
                    text = reply.get("title", "")
                sender = m.get("from", "")
                messages.append(Incoming(msg_id=m.get("id", ""), phone=sender, text=text,
                                         profile_name=names.get(sender, ""), kind=kind))
    return messages


class WhatsAppClient:
    def __init__(self, token: str, phone_number_id: str, api_version: str = "v21.0"):
        self.token = token
        self.url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"

    def send_text(self, to: str, body: str) -> bool:
        payload = {"messaging_product": "whatsapp", "to": to, "type": "text",
                   "text": {"preview_url": False, "body": body[:4096]}}
        try:
            r = requests.post(self.url, json=payload, timeout=20,
                              headers={"Authorization": f"Bearer {self.token}"})
        except requests.RequestException as exc:
            log.error("Send to %s failed: %s", to, exc)
            return False
        if not r.ok:
            log.error("Send to %s failed: %s %s", to, r.status_code, r.text[:500])
        return r.ok

    def mark_read(self, msg_id: str) -> None:
        try:
            requests.post(self.url, timeout=10, headers={"Authorization": f"Bearer {self.token}"},
                          json={"messaging_product": "whatsapp", "status": "read",
                                "message_id": msg_id})
        except requests.RequestException:
            pass
