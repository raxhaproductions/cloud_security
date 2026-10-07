"""Chat with the bot in your terminal - no WhatsApp needed.

    python -m autobot.simulate                      # as a customer
    python -m autobot.simulate --phone 923001234567  # as an admin number from .env

Everything is written to the same Excel file as the real bot.
"""
import argparse
import itertools
import logging

from .bot import Bot
from .config import load_settings
from .whatsapp import Incoming


class ConsoleSender:
    def __init__(self, me):
        self.me = me

    def send_text(self, to, body):
        who = "BOT" if to == self.me else f"BOT -> {to}"
        print(f"\n[{who}]\n{body}\n")
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phone", default="923330000000", help="pretend to be this number")
    parser.add_argument("--name", default="Test Customer", help="WhatsApp profile name")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    settings = load_settings()
    bot = Bot(settings, ConsoleSender(args.phone))
    print(f"Simulating {args.phone}. LLM: {'on' if bot.llm.is_up() else 'off/unreachable'}. "
          f"Excel: {settings.excel_path}\nType a message (Ctrl+C to quit).\n")
    counter = itertools.count()
    try:
        while True:
            text = input("[YOU] ")
            bot.process(Incoming(msg_id=f"sim-{args.phone}-{next(counter)}-{id(text)}",
                                 phone=args.phone, text=text, profile_name=args.name))
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")


if __name__ == "__main__":
    main()
