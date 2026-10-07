"""Cleaning and validation of the customer details we collect."""
import re

_CNIC_DIGITS = re.compile(r"\d")

_NAME_PREFIX = re.compile(
    r"^(assalam[ou\s-]*alaikum|aoa|salam|hi|hello|hey)?[\s,!.]*"
    r"(my name is|my name's|my name|name is|name:|name|i am|i'm|im|this is|it's|its|"
    r"mera naam|mera nam|mera name|main|mai|me)?\s*",
    re.IGNORECASE,
)
_NAME_SUFFIX = re.compile(r"\s+(hai|hy|he|hoon|hun|hu|here|speaking)\s*[.!]*$", re.IGNORECASE)

_CITY_PREFIX = re.compile(
    r"^(i am from|i'm from|im from|i live in|from|city is|city:|city|main|mai|me)\s+",
    re.IGNORECASE,
)
_CITY_SUFFIX = re.compile(r"\s+(se|say|sy|city|mein|main|me)?\s*(hoon|hun|hu|hai|hy|rehta|rehti)?[\s.!]*$", re.IGNORECASE)


def digits(text: str) -> str:
    return "".join(_CNIC_DIGITS.findall(text or ""))


def normalize_cnic(text: str):
    """Return the CNIC as 12345-1234567-1, or None if it is not 13 digits."""
    d = digits(text)
    if len(d) != 13:
        return None
    return f"{d[:5]}-{d[5:12]}-{d[12]}"


def normalize_phone(text: str) -> str:
    """Normalise Pakistani numbers to international form (923001234567).

    Numbers from other countries are returned as plain digits.
    """
    d = digits(str(text or ""))
    if d.startswith("0092"):
        d = d[2:]
    if d.startswith("03") and len(d) == 11:
        d = "92" + d[1:]
    elif d.startswith("3") and len(d) == 10:
        d = "92" + d
    return d


def _title(text: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in text.split())


def clean_name(text: str):
    """Pull a person's name out of a message like 'my name is ali khan'."""
    text = (text or "").strip()
    text = _NAME_PREFIX.sub("", text, count=1)
    text = _NAME_SUFFIX.sub("", text)
    text = re.sub(r"[^A-Za-z؀-ۿ .'-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .-'")
    if not is_valid_name(text):
        return None
    return _title(text)


def is_valid_name(text: str) -> bool:
    if not text or len(text) < 2 or len(text) > 50:
        return False
    if len(text.split()) > 5:
        return False
    return any(ch.isalpha() for ch in text)


def clean_city(text: str):
    text = (text or "").strip()
    text = _CITY_PREFIX.sub("", text, count=1)
    text = _CITY_SUFFIX.sub("", text)
    text = re.sub(r"[^A-Za-z؀-ۿ .-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .-")
    if not text or len(text) > 40 or len(text.split()) > 4:
        return None
    return _title(text)
