import hashlib
import hmac
import json
from dataclasses import replace

from autobot.app import create_app
from autobot.bot import Bot
from conftest import FakeLLM, RecordingSender


def payload(text, msg_id="wamid.1", phone="923005555555"):
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": phone, "profile": {"name": "Hamza"}}],
        "messages": [{"from": phone, "id": msg_id, "type": "text", "text": {"body": text}}],
    }}]}]}


def test_verify_endpoint(settings):
    client = create_app(Bot(settings, RecordingSender(), llm=FakeLLM())).test_client()
    ok = client.get("/webhook?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=42")
    assert ok.status_code == 200 and ok.data == b"42"
    assert client.get("/webhook?hub.mode=subscribe&hub.verify_token=x&hub.challenge=1").status_code == 403


def test_message_is_processed_and_answered(settings):
    sender = RecordingSender()
    app = create_app(Bot(settings, sender, llm=FakeLLM()))
    r = app.test_client().post("/webhook", json=payload("hello"))
    assert r.status_code == 200
    app.config["JOBS"].join()
    assert sender.sent and sender.sent[0][0] == "923005555555"
    assert "full name" in sender.sent[0][1]


def test_signature_checked_when_secret_set(settings):
    settings = replace(settings, wa_app_secret="topsecret")
    client = create_app(Bot(settings, RecordingSender(), llm=FakeLLM())).test_client()
    body = json.dumps(payload("hi")).encode()
    assert client.post("/webhook", data=body, content_type="application/json").status_code == 401
    sig = "sha256=" + hmac.new(b"topsecret", body, hashlib.sha256).hexdigest()
    r = client.post("/webhook", data=body, content_type="application/json",
                    headers={"X-Hub-Signature-256": sig})
    assert r.status_code == 200
