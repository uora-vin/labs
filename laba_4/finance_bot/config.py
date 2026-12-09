"""Настройки бота, которые берутся из переменных окружения.

Все значения читаются один раз при старте. Если токен не задан,
бот не запускается и подсказывает, что положить в .env.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PROXY_URL = os.getenv("TELEGRAM_PROXY_URL", "").strip()

DB_PATH = Path(
    os.getenv("DB_PATH", "").strip() or BASE_DIR / "data" / "bot.sqlite3"
).expanduser()
if not DB_PATH.is_absolute():
    # Относительный путь в .env считается от папки с кодом, а не от
    # текущего каталога: иначе база окажется там, откуда запустили.
    DB_PATH = BASE_DIR / DB_PATH

CBR_TIMEOUT = float(os.getenv("CBR_TIMEOUT", "15"))


class ConfigError(RuntimeError):
    """Не хватает обязательной настройки."""


def require_token() -> str:
    """Возвращает токен или объясняет, откуда его взять."""
    if not BOT_TOKEN:
        raise ConfigError(
            "Не найден BOT_TOKEN. Создайте файл .env рядом с bot.py "
            "и добавьте строку BOT_TOKEN=токен от @BotFather."
        )
    return BOT_TOKEN
