"""Settings loaded from the .env file (see .env.example)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _path(name: str, default: str) -> Path:
    path = Path(os.getenv(name) or default)
    return path if path.is_absolute() else BASE_DIR / path


@dataclass(frozen=True)
class Settings:
    business_name: str = "Our Auto Showroom"
    admin_numbers: tuple = ()
    notify_admins: bool = True

    wa_access_token: str = ""
    wa_phone_number_id: str = ""
    wa_verify_token: str = ""
    wa_app_secret: str = ""
    wa_api_version: str = "v21.0"

    llm_enabled: bool = True
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    llm_timeout: int = 60

    excel_path: Path = BASE_DIR / "data" / "customers.xlsx"
    excel_customer_sheet: str = "Customers"
    excel_messages_sheet: str = "Messages"
    db_path: Path = BASE_DIR / "data" / "bot.db"
    business_info_path: Path = BASE_DIR / "business_info.md"

    host: str = "0.0.0.0"
    port: int = 5000


def load_settings() -> Settings:
    admins = tuple(
        "".join(ch for ch in n if ch.isdigit())
        for n in os.getenv("ADMIN_NUMBERS", "").split(",")
        if n.strip()
    )
    return Settings(
        business_name=os.getenv("BUSINESS_NAME", Settings.business_name),
        admin_numbers=admins,
        notify_admins=_bool("NOTIFY_ADMINS", True),
        wa_access_token=os.getenv("WA_ACCESS_TOKEN", ""),
        wa_phone_number_id=os.getenv("WA_PHONE_NUMBER_ID", ""),
        wa_verify_token=os.getenv("WA_VERIFY_TOKEN", ""),
        wa_app_secret=os.getenv("WA_APP_SECRET", ""),
        wa_api_version=os.getenv("WA_API_VERSION", Settings.wa_api_version),
        llm_enabled=_bool("LLM_ENABLED", True),
        ollama_url=os.getenv("OLLAMA_URL", Settings.ollama_url).rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", Settings.ollama_model),
        llm_timeout=int(os.getenv("LLM_TIMEOUT", "60")),
        excel_path=_path("EXCEL_PATH", "data/customers.xlsx"),
        excel_customer_sheet=os.getenv("EXCEL_CUSTOMER_SHEET", "Customers"),
        excel_messages_sheet=os.getenv("EXCEL_MESSAGES_SHEET", "Messages"),
        db_path=_path("DB_PATH", "data/bot.db"),
        business_info_path=_path("BUSINESS_INFO_PATH", "business_info.md"),
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "5000")),
    )
