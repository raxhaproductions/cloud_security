import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autobot.bot import Bot  # noqa: E402
from autobot.config import Settings  # noqa: E402

ADMIN = "923001111111"


class FakeLLM:
    """Stands in for Ollama. With answers=None it behaves like the LLM is offline."""

    def __init__(self, answers=None):
        self.answers = answers
        self.questions = []

    def polish(self, draft, customer_text=""):
        return draft

    def extract(self, kind, text):
        return None

    def classify_interest(self, text, options):
        return None

    def answer(self, question, customer, history):
        self.questions.append(question)
        return self.answers

    def is_up(self):
        return self.answers is not None


class RecordingSender:
    def __init__(self):
        self.sent = []

    def send_text(self, to, body):
        self.sent.append((to, body))
        return True


@pytest.fixture
def settings(tmp_path):
    return Settings(business_name="Test Autos", admin_numbers=(ADMIN,),
                    excel_path=tmp_path / "customers.xlsx", db_path=tmp_path / "bot.db",
                    business_info_path=tmp_path / "info.md", wa_verify_token="verify-me")


@pytest.fixture
def make_bot(settings):
    def _make(llm=None):
        return Bot(settings, RecordingSender(), llm=llm or FakeLLM())
    return _make
