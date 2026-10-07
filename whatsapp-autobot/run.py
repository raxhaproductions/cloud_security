"""Start the WhatsApp bot server:  python run.py"""
import logging
from logging.handlers import RotatingFileHandler

from autobot.app import create_app
from autobot.bot import Bot
from autobot.config import BASE_DIR, load_settings
from autobot.whatsapp import WhatsAppClient


def main():
    (BASE_DIR / "data").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(),
                  RotatingFileHandler(BASE_DIR / "data" / "bot.log", maxBytes=2_000_000,
                                      backupCount=5, encoding="utf-8")],
    )
    settings = load_settings()
    if not (settings.wa_access_token and settings.wa_phone_number_id and settings.wa_verify_token):
        raise SystemExit("Fill WA_ACCESS_TOKEN, WA_PHONE_NUMBER_ID and WA_VERIFY_TOKEN in .env first "
                         "(or try `python -m autobot.simulate`).")
    client = WhatsAppClient(settings.wa_access_token, settings.wa_phone_number_id,
                            settings.wa_api_version)
    bot = Bot(settings, client)
    if bot.store.flush_pending():
        logging.info("Excel file: %s", settings.excel_path)
    if not bot.llm.is_up():
        logging.warning("Ollama not reachable at %s - bot will send plain replies.",
                        settings.ollama_url)
    app = create_app(bot, mark_read=client.mark_read)
    try:
        from waitress import serve
        logging.info("Listening on http://%s:%s/webhook", settings.host, settings.port)
        serve(app, host=settings.host, port=settings.port, threads=4)
    except ImportError:
        app.run(host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
