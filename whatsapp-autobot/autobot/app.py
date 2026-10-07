"""Flask web server that receives WhatsApp webhooks from Meta."""
import logging
import queue
import threading

from flask import Flask, abort, jsonify, request

from .bot import Bot
from .whatsapp import parse_webhook, verify_signature

log = logging.getLogger(__name__)


def create_app(bot: Bot, mark_read=None) -> Flask:
    app = Flask(__name__)
    settings = bot.settings
    jobs = queue.Queue()

    # One worker handles messages in order, so replies to a customer never get
    # mixed up and the Excel file is only written by one thread.
    def worker():
        while True:
            msg = jobs.get()
            try:
                if mark_read:
                    mark_read(msg.msg_id)
                bot.process(msg)
            except Exception:
                log.exception("Failed to handle message from %s", msg.phone)
            finally:
                jobs.task_done()

    threading.Thread(target=worker, daemon=True, name="bot-worker").start()
    app.config["JOBS"] = jobs

    @app.get("/webhook")
    def verify():
        if (request.args.get("hub.mode") == "subscribe"
                and settings.wa_verify_token
                and request.args.get("hub.verify_token") == settings.wa_verify_token):
            return request.args.get("hub.challenge", ""), 200
        abort(403)

    @app.post("/webhook")
    def receive():
        raw = request.get_data()
        if not verify_signature(settings.wa_app_secret, raw,
                                request.headers.get("X-Hub-Signature-256", "")):
            abort(401)
        for msg in parse_webhook(request.get_json(silent=True) or {}):
            jobs.put(msg)
        return "ok", 200  # answer Meta fast; replies are sent by the worker

    @app.get("/health")
    def health():
        return jsonify(status="ok", llm=bot.llm.is_up(), queued=jobs.qsize())

    return app
