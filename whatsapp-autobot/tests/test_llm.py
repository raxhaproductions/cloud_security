import requests

from autobot import llm as llm_mod
from autobot.llm import OllamaLLM


class FakeResponse:
    def __init__(self, content):
        self.content = content
        self.ok = True

    def raise_for_status(self):
        pass

    def json(self):
        return {"message": {"content": self.content}}


def make(monkeypatch, content=None, error=False):
    calls = []

    def post(url, json, timeout):
        calls.append(json)
        if error:
            raise requests.ConnectionError("ollama not running")
        return FakeResponse(content)

    monkeypatch.setattr(llm_mod.requests, "post", post)
    return OllamaLLM("http://x", "m", "Test Autos"), calls


def test_polish_uses_model_output(monkeypatch):
    llm, calls = make(monkeypatch, "<think>hmm</think>Walaikum Salam! Aap ka naam kya hai?")
    assert llm.polish("What is your name?", "salam") == "Walaikum Salam! Aap ka naam kya hai?"
    assert calls[0]["model"] == "m" and calls[0]["stream"] is False


def test_polish_falls_back_when_ollama_down(monkeypatch):
    llm, calls = make(monkeypatch, error=True)
    assert llm.polish("Hello", "hi") == "Hello"
    assert llm.polish("Again", "hi") == "Again"
    assert len(calls) == 1  # backs off instead of waiting on every message


def test_extract_rejects_invented_values(monkeypatch):
    llm, _ = make(monkeypatch, '{"value": "Muhammad Ali"}')
    assert llm.extract("name", "mera naam ali hai") is None
    llm, _ = make(monkeypatch, '{"value": "Ali"}')
    assert llm.extract("name", "mera naam ali hai") == "Ali"


def test_classify_interest(monkeypatch):
    llm, _ = make(monkeypatch, '{"value": "3"}')
    assert llm.classify_interest("gari ka engine awaz kar raha", {"3": "Service"}) == "3"
