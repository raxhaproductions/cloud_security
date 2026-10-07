"""Builds all the parts and runs one incoming message through them."""
import logging

from .config import Settings
from .conversation import ConversationEngine
from .excel_store import ExcelStore
from .llm import OllamaLLM
from .sessions import SessionStore
from .whatsapp import Incoming

log = logging.getLogger(__name__)


class Bot:
    def __init__(self, settings: Settings, sender, llm=None, store=None, sessions=None):
        self.settings = settings
        self.sender = sender  # anything with send_text(to, body)
        self.store = store or ExcelStore(settings.excel_path, settings.excel_customer_sheet,
                                         settings.excel_messages_sheet)
        self.sessions = sessions or SessionStore(settings.db_path)
        self.llm = llm or OllamaLLM(settings.ollama_url, settings.ollama_model,
                                    settings.business_name, _read(settings.business_info_path),
                                    enabled=settings.llm_enabled, timeout=settings.llm_timeout)
        self.engine = ConversationEngine(settings, self.sessions, self.store, self.llm)

    def process(self, msg: Incoming) -> list:
        if not self.sessions.first_time(msg.msg_id):
            return []
        is_admin = msg.phone in self.settings.admin_numbers
        name = self.sessions.get(msg.phone).data.get("name") or msg.profile_name
        if not is_admin:
            self.store.log_message(msg.phone, name, "IN", msg.text or f"[{msg.kind}]")
        replies = self.engine.handle(msg.phone, msg.text, msg.profile_name, msg.kind)
        for out in replies:
            self.sender.send_text(out.to, out.text)
            if out.to not in self.settings.admin_numbers:
                to_name = self.sessions.get(out.to).data.get("name", "")
                self.store.log_message(out.to, to_name, "OUT", out.text)
        return replies


def _read(path):
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        log.warning("Business info file %s not found; LLM answers will be generic.", path)
        return ""
