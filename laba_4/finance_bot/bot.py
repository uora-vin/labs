"""Точка входа бота: собирает зависимости и запускает polling.

Настройки читаются из .env (см. config.py), пользовательские
данные лежат в SQLite (storage.py), данные о курсах приходят
из API ЦБ (cbr.py).
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.types import ErrorEvent
from aiogram.fsm.storage.memory import MemoryStorage

import config
from cbr import CbrClient
from handlers import router
from storage import Storage

logger = logging.getLogger(__name__)


async def handle_errors(event: ErrorEvent) -> bool:
    """Гасит сетевые сбои: вместо трейсбека одна строка в журнале.

    Если Telegram недоступен, отправлять ответ всё равно некуда, поэтому
    обновление считается обработанным, а бот продолжает ждать следующие.
    """
    if isinstance(event.exception, TelegramNetworkError):
        logger.warning("Нет связи с Telegram: %s", event.exception)
        return True
    return False


def setup_logging() -> None:
    """Настраивает простой вывод журнала в консоль."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def make_bot(token: str) -> Bot:
    """Создаёт бота; при необходимости подключает прокси из .env."""
    session = None
    if config.PROXY_URL:
        session = AiohttpSession(proxy=config.PROXY_URL)
        logger.info("Запросы к Telegram идут через прокси %s", config.PROXY_URL)
    return Bot(
        token=token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


async def main() -> None:
    """Собирает все части бота и запускает polling."""
    setup_logging()
    token = config.require_token()
    storage = Storage(config.DB_PATH)
    cbr = CbrClient(timeout=config.CBR_TIMEOUT)
    bot = make_bot(token)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.errors.register(handle_errors)
    dispatcher.include_router(router)
    dispatcher["storage"] = storage
    dispatcher["cbr"] = cbr
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Бот запущен, база: %s", storage.path)
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        await cbr.close()
        await bot.session.close()
        storage.close()
        logger.info("Бот остановлен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except config.ConfigError as error:
        print(f"Ошибка запуска: {error}")
    except (KeyboardInterrupt, SystemExit):
        print("Работа бота прервана пользователем.")
