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
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    ErrorEvent,
    FSInputFile,
    InputProfilePhotoStatic,
)

import config
import texts
from cbr import CbrClient
from handlers import router
from storage import Storage

logger = logging.getLogger(__name__)

BOT_COMMANDS = (
    BotCommand(command="start", description="Открыть меню бота"),
    BotCommand(command="menu", description="Главное меню"),
    BotCommand(command="help", description="Как пользоваться ботом"),
    BotCommand(command="rates", description="Курсы ЦБ и ключевая ставка"),
    BotCommand(command="chart", description="График ставки и курсов за год"),
    BotCommand(command="settings", description="Настройки по умолчанию"),
    BotCommand(command="history", description="Последние расчёты"),
    BotCommand(command="cancel", description="Отменить ввод"),
)

LOGO_PATH = config.BASE_DIR / "assets" / "logo.png"


async def publish_commands(bot: Bot) -> None:
    """Показывает команды в кнопке «Меню» рядом с полем ввода.

    Без этого списка Telegram рисует пустое меню: команды пришлось бы
    вводить в BotFather. Сбой связи не мешает боту запуститься.
    """
    try:
        await bot.set_my_commands(list(BOT_COMMANDS))
        logger.info("Меню команд обновлено: %s", len(BOT_COMMANDS))
    except TelegramNetworkError as error:
        logger.warning("Не удалось обновить меню команд: %s", error)


async def publish_profile(bot: Bot) -> None:
    """Ставит аватарку и описание — их видно в карточке бота.

    Файл аватарки лежит в репозитории, поэтому после переноса проекта
    профиль восстанавливается сам. Неудача не мешает запуску.
    """
    try:
        if LOGO_PATH.exists():
            photo = InputProfilePhotoStatic(photo=FSInputFile(LOGO_PATH))
            await bot.set_my_profile_photo(photo=photo)
        await bot.set_my_description(texts.BOT_DESCRIPTION)
        await bot.set_my_short_description(texts.BOT_SHORT_DESCRIPTION)
        logger.info("Профиль бота обновлён")
    except TelegramNetworkError as error:
        logger.warning("Не удалось обновить профиль бота: %s", error)
    except TelegramBadRequest as error:
        logger.warning("Telegram отклонил профиль бота: %s", error)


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
        await publish_commands(bot)
        await publish_profile(bot)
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
