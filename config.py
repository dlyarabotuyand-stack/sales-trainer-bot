import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY", "")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID", "")
DATABASE_PATH = os.getenv("DATABASE_PATH", "bot.db")
PORT = int(os.getenv("PORT", "8080"))

MAX_EXCHANGES = 8
WARN_AT_EXCHANGE = 5
YANDEX_MODEL = "yandexgpt-lite"


def validate_config() -> None:
    missing = []

    if not TELEGRAM_BOT_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not YANDEX_API_KEY:
        missing.append("YANDEX_API_KEY")
    if not YANDEX_FOLDER_ID:
        missing.append("YANDEX_FOLDER_ID")

    if missing:
        names = ", ".join(missing)
        raise RuntimeError(
            "Missing required environment variables: "
            f"{names}. Check your .env file or hosting platform secrets."
        )
