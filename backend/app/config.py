import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default) or default


ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY")
LLM_MODEL = env("LLM_MODEL", "claude-opus-5-5")
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
MERCHANT_URL = env("MERCHANT_URL", "http://localhost:8001")

OBP_MODE = env("OBP_MODE", "mock")
OBP_BASE_URL = env("OBP_BASE_URL", "https://apisandbox.openbankproject.com")
OBP_API_VERSION = env("OBP_API_VERSION", "v5.1.0")
OBP_USERNAME = env("OBP_USERNAME")
OBP_PASSWORD = env("OBP_PASSWORD")
OBP_CONSUMER_KEY = env("OBP_CONSUMER_KEY")
OBP_BANK_ID = env("OBP_BANK_ID")
OBP_ACCOUNT_ID = env("OBP_ACCOUNT_ID")

MANDATE = {
    "id": "mandate-001",
    "holder": "Utente demo",
    "max_per_order": float(env("MANDATE_MAX_PER_ORDER", "60")),
    "max_per_month": float(env("MANDATE_MAX_PER_MONTH", "150")),
    "price_tolerance_pct": float(env("MANDATE_PRICE_TOLERANCE_PCT", "10")),
    "step_up_above": float(env("MANDATE_STEP_UP_ABOVE", "40")),
    "allowed_merchants": ["torrefazione-aurora", "crocchette-felici"],
    "only_reorders": True,
}
