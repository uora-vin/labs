"""Обработчики сообщений и кнопок.

Каждый расчёт идёт по шагам: бот спрашивает по одному значению,
хранит ответы в FSM-состоянии и в конце считает результат.
Ошибочный ввод не роняет бота: пользователь получает подсказку
и может повторить попытку или нажать /cancel.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardMarkup,
    Message,
)

import charts
import texts
from cbr import CbrClient, CbrError
from finance import (
    FinanceError,
    annuity_plan,
    convert_amount,
    deposit_plan,
    differentiated_plan,
    investment_plan,
    parse_amount,
    parse_months,
    parse_rate,
)
from keyboards import (
    back_to_menu,
    cancel_only,
    capitalization,
    convert_currencies,
    credit_kinds,
    currency_menu,
    main_menu,
    quick_amounts,
    quick_rates,
    quick_terms,
    rates_menu,
    settings_menu,
)
from storage import Storage, StorageError

router = Router()


class CreditFlow(StatesGroup):
    """Шаги расчёта кредита."""

    amount = State()
    rate = State()
    term = State()


class DepositFlow(StatesGroup):
    """Шаги расчёта вклада."""

    amount = State()
    rate = State()
    term = State()
    capitalized = State()


class InvestFlow(StatesGroup):
    """Шаги расчёта накоплений."""

    start = State()
    monthly = State()
    rate = State()
    term = State()


class ConvertFlow(StatesGroup):
    """Шаги конвертации по курсу ЦБ."""

    amount = State()


class SettingsFlow(StatesGroup):
    """Ввод ставки и срока по умолчанию."""

    rate = State()
    term = State()


async def _edit(
    callback: CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup,
) -> None:
    """Меняет текст сообщения, из которого нажали кнопку."""
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


async def _finish(
    state: FSMContext,
    message: Message,
    text: str,
    title: str,
    storage: Storage,
    user_id: int,
    kind: str = "calc",
) -> None:
    """Очищает состояние, отправляет результат и пишет его в историю."""
    await state.clear()
    try:
        storage.add_calculation(user_id, kind, title)
    except StorageError:
        pass
    await message.answer(text, reply_markup=back_to_menu())


# ----------------------------------------------------------------------
# Старт, помощь, меню
# ----------------------------------------------------------------------
@router.message(CommandStart())
async def start(message: Message, state: FSMContext, storage: Storage) -> None:
    """Приветствие и главное меню."""
    await state.clear()
    user_id = message.from_user.id
    await message.answer(
        texts.start_text(storage.settings(user_id)),
        reply_markup=main_menu(),
    )


@router.message(Command("menu"))
async def menu(message: Message, state: FSMContext, storage: Storage) -> None:
    """Повторно показывает меню."""
    await state.clear()
    await message.answer(
        texts.menu_text(storage.settings(message.from_user.id)),
        reply_markup=main_menu(),
    )


@router.message(Command("help"))
async def help_message(message: Message) -> None:
    """Справка по командам."""
    await message.answer(texts.HELP_TEXT, reply_markup=back_to_menu())


@router.message(Command("settings"))
async def settings_command(message: Message, storage: Storage) -> None:
    """Настройки по умолчанию без захода в меню."""
    await message.answer(
        texts.settings_text(storage.settings(message.from_user.id)),
        reply_markup=settings_menu(),
    )


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext) -> None:
    """Прерывает текущий ввод."""
    await state.clear()
    await message.answer(
        texts.CANCELLED_TEXT,
        reply_markup=main_menu(),
    )


@router.callback_query(F.data == "back:cancel")
async def cancel_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Отмена по кнопке."""
    await state.clear()
    await _edit(callback, texts.CANCELLED_TEXT, main_menu())


@router.callback_query(F.data == "back:menu")
async def back(
    callback: CallbackQuery,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Возврат в главное меню."""
    await state.clear()
    await _edit(
        callback,
        texts.menu_text(storage.settings(callback.from_user.id)),
        main_menu(),
    )


@router.callback_query(F.data.startswith("menu:"))
async def menu_button(
    callback: CallbackQuery,
    state: FSMContext,
    storage: Storage,
    cbr: CbrClient,
) -> None:
    """Переходы по разделам главного меню."""
    section = callback.data.split(":", 1)[1]
    user_id = callback.from_user.id
    await state.clear()
    if section == "credit":
        await _edit(callback, "Какой платёж считаем?", credit_kinds())
    elif section == "deposit":
        await state.set_state(DepositFlow.amount)
        await _edit(callback, texts.ASK_DEPOSIT_AMOUNT, quick_amounts())
    elif section == "invest":
        await state.set_state(InvestFlow.start)
        await _edit(callback, texts.ASK_INVEST_START, quick_amounts())
    elif section == "rates":
        await _show_rates(callback, cbr)
    elif section == "convert":
        await _start_convert(callback, state, storage)
    elif section == "settings":
        await _edit(
            callback,
            texts.settings_text(storage.settings(user_id)),
            settings_menu(),
        )
    elif section == "history":
        items = storage.calculations(user_id)
        await _edit(callback, texts.history_text(items), back_to_menu())
    elif section == "help":
        await _edit(callback, texts.HELP_TEXT, back_to_menu())


# ----------------------------------------------------------------------
# Курсы ЦБ
# ----------------------------------------------------------------------
async def _show_rates(callback: CallbackQuery, cbr: CbrClient) -> None:
    """Показывает курсы валют и ключевую ставку в том же сообщении."""
    await callback.message.edit_text(
        "Запрашиваю данные ЦБ...",
        reply_markup=back_to_menu(),
    )
    try:
        board, key_rate = await asyncio.gather(
            cbr.daily_rates(),
            cbr.key_rate_now(),
        )
    except CbrError as exc:
        await callback.message.edit_text(
            texts.error_text(str(exc)),
            reply_markup=back_to_menu(),
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        texts.rates_text(board, key_rate),
        reply_markup=rates_menu(),
    )
    await callback.answer()


@router.message(Command("rates"))
async def rates(message: Message, cbr: CbrClient) -> None:
    """Курсы ЦБ по команде /rates."""
    try:
        board, key_rate = await asyncio.gather(
            cbr.daily_rates(),
            cbr.key_rate_now(),
        )
    except CbrError as exc:
        await message.answer(
            texts.error_text(str(exc)),
            reply_markup=back_to_menu(),
        )
        return
    await message.answer(
        texts.rates_text(board, key_rate),
        reply_markup=rates_menu(),
    )


# ----------------------------------------------------------------------
# График ставки и курсов
# ----------------------------------------------------------------------
CHART_DAYS = 365


async def _safe(call: Any) -> list[Any]:
    """Возвращает ряд ЦБ или пустой список, если запрос не удался."""
    try:
        return await call
    except CbrError:
        return []


async def _send_chart(message: Message, cbr: CbrClient) -> None:
    """Строит картинку в памяти и отправляет её фотографией."""
    end = date.today()
    start = end - timedelta(days=CHART_DAYS)
    key_rates, usd, eur = await asyncio.gather(
        _safe(cbr.key_rate_history(start, end)),
        _safe(cbr.history("USD", start, end)),
        _safe(cbr.history("EUR", start, end)),
    )
    if not (key_rates or usd or eur):
        await message.answer(
            texts.error_text(texts.CHART_EMPTY),
            reply_markup=back_to_menu(),
        )
        return
    png = charts.chart_png(
        key_rates,
        {"USD": usd, "EUR": eur},
        "Ключевая ставка и курсы валют",
    )
    await message.answer_photo(
        BufferedInputFile(png, filename="chart.png"),
        caption=texts.chart_caption(start, end),
        reply_markup=back_to_menu(),
    )


@router.callback_query(F.data == "chart:show")
async def chart_button(callback: CallbackQuery, cbr: CbrClient) -> None:
    """График по кнопке на экране курсов."""
    await callback.answer()
    await _send_chart(callback.message, cbr)


@router.message(Command("chart"))
async def chart(message: Message, cbr: CbrClient) -> None:
    """График за год по команде /chart."""
    await _send_chart(message, cbr)


# ----------------------------------------------------------------------
# Кредит
# ----------------------------------------------------------------------
@router.callback_query(F.data.startswith("kind:"))
async def credit_start(callback: CallbackQuery, state: FSMContext) -> None:
    """Пользователь выбрал вид платежа."""
    kind = callback.data.split(":", 1)[1]
    await state.set_state(CreditFlow.amount)
    await state.update_data(kind=kind)
    await _edit(callback, texts.ASK_CREDIT_AMOUNT, quick_amounts())


@router.message(CreditFlow.amount)
async def credit_amount(message: Message, state: FSMContext, storage: Storage) -> None:
    """Сумма кредита текстом."""
    try:
        amount = parse_amount(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(amount=amount)
    await state.set_state(CreditFlow.rate)
    settings = storage.settings(message.from_user.id)
    await message.answer(
        f"{texts.ASK_CREDIT_RATE}\n"
        f"<i>По умолчанию: {texts.percent(float(settings['rate']))}%</i>",
        reply_markup=quick_rates(),
    )


@router.callback_query(CreditFlow.amount, F.data.startswith("amount:"))
async def credit_amount_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Сумма кредита кнопкой."""
    await state.update_data(amount=float(callback.data.split(":", 1)[1]))
    await state.set_state(CreditFlow.rate)
    await _edit(callback, texts.ASK_CREDIT_RATE, quick_rates())


@router.message(CreditFlow.rate)
async def credit_rate(message: Message, state: FSMContext) -> None:
    """Ставка по кредиту текстом."""
    try:
        rate = parse_rate(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(rate=rate)
    await state.set_state(CreditFlow.term)
    await message.answer(texts.ASK_CREDIT_TERM, reply_markup=quick_terms())


@router.callback_query(CreditFlow.rate, F.data.startswith("rate:"))
async def credit_rate_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Ставка по кредиту кнопкой."""
    await state.update_data(rate=float(callback.data.split(":", 1)[1]))
    await state.set_state(CreditFlow.term)
    await _edit(callback, texts.ASK_CREDIT_TERM, quick_terms())


@router.message(CreditFlow.term)
async def credit_term(
    message: Message,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Срок кредита текстом: считаем и показываем результат."""
    try:
        months = parse_months(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    data = await state.get_data()
    await _credit_result(
        message,
        state,
        storage,
        data,
        months,
        message.from_user.id,
    )


@router.callback_query(CreditFlow.term, F.data.startswith("term:"))
async def credit_term_button(
    callback: CallbackQuery,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Срок кредита кнопкой: считаем и показываем результат."""
    months = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    await state.clear()
    await callback.answer()
    await _credit_result(
        callback.message,
        state,
        storage,
        data,
        months,
        callback.from_user.id,
    )


async def _credit_result(
    message: Message,
    state: FSMContext,
    storage: Storage,
    data: dict[str, Any],
    months: int,
    user_id: int,
) -> None:
    """Считает кредит и отправляет ответ."""
    amount = data["amount"]
    rate = data["rate"]
    kind = data.get("kind", "annuity")
    if kind == "diff":
        plan = differentiated_plan(amount, rate, months)
    else:
        plan = annuity_plan(amount, rate, months)
    title = (
        f"Кредит {plan.kind.lower()}: {texts.money(amount)} ₽ "
        f"на {months} мес."
    )
    await _finish(
        state,
        message,
        texts.credit_text(plan),
        title,
        storage,
        user_id,
        "credit",
    )


# ----------------------------------------------------------------------
# Вклад
# ----------------------------------------------------------------------
@router.message(DepositFlow.amount)
async def deposit_amount(message: Message, state: FSMContext) -> None:
    """Сумма вклада текстом."""
    try:
        amount = parse_amount(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(amount=amount)
    await state.set_state(DepositFlow.rate)
    await message.answer(texts.ASK_DEPOSIT_RATE, reply_markup=quick_rates())


@router.callback_query(DepositFlow.amount, F.data.startswith("amount:"))
async def deposit_amount_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Сумма вклада кнопкой."""
    await state.update_data(amount=float(callback.data.split(":", 1)[1]))
    await state.set_state(DepositFlow.rate)
    await _edit(callback, texts.ASK_DEPOSIT_RATE, quick_rates())


@router.message(DepositFlow.rate)
async def deposit_rate(message: Message, state: FSMContext) -> None:
    """Ставка по вкладу."""
    try:
        rate = parse_rate(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(rate=rate)
    await state.set_state(DepositFlow.term)
    await message.answer(texts.ASK_DEPOSIT_TERM, reply_markup=quick_terms())


@router.callback_query(DepositFlow.rate, F.data.startswith("rate:"))
async def deposit_rate_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Ставка по вкладу кнопкой."""
    await state.update_data(rate=float(callback.data.split(":", 1)[1]))
    await state.set_state(DepositFlow.term)
    await _edit(callback, texts.ASK_DEPOSIT_TERM, quick_terms())


@router.message(DepositFlow.term)
async def deposit_term(message: Message, state: FSMContext) -> None:
    """Срок вклада: переходим к вопросу о капитализации."""
    try:
        months = parse_months(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(term=months)
    await state.set_state(DepositFlow.capitalized)
    await message.answer(
        texts.ASK_CAPITALIZATION,
        reply_markup=capitalization(),
    )


@router.callback_query(DepositFlow.term, F.data.startswith("term:"))
async def deposit_term_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Срок вклада кнопкой."""
    await state.update_data(term=int(callback.data.split(":", 1)[1]))
    await state.set_state(DepositFlow.capitalized)
    await _edit(callback, texts.ASK_CAPITALIZATION, capitalization())


@router.callback_query(DepositFlow.capitalized, F.data.startswith("cap:"))
async def deposit_finish(
    callback: CallbackQuery,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Капитализация выбрана — считаем вклад."""
    data = await state.get_data()
    capitalized = callback.data.split(":", 1)[1] == "1"
    plan = deposit_plan(
        data["amount"],
        data["rate"],
        data["term"],
        capitalized,
    )
    title = (
        f"Вклад: {texts.money(plan.amount)} ₽ "
        f"на {plan.months} мес."
    )
    await callback.answer()
    await _finish(
        state,
        callback.message,
        texts.deposit_text(plan),
        title,
        storage,
        callback.from_user.id,
        "deposit",
    )


# ----------------------------------------------------------------------
# Накопления
# ----------------------------------------------------------------------
@router.message(InvestFlow.start)
async def invest_start(message: Message, state: FSMContext) -> None:
    """Стартовый взнос текстом."""
    try:
        start_amount = parse_amount(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(start=start_amount)
    await state.set_state(InvestFlow.monthly)
    await message.answer(texts.ASK_INVEST_MONTHLY, reply_markup=quick_amounts())


@router.callback_query(InvestFlow.start, F.data.startswith("amount:"))
async def invest_start_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Стартовый взнос кнопкой."""
    await state.update_data(start=float(callback.data.split(":", 1)[1]))
    await state.set_state(InvestFlow.monthly)
    await _edit(callback, texts.ASK_INVEST_MONTHLY, quick_amounts())


@router.message(InvestFlow.monthly)
async def invest_monthly(message: Message, state: FSMContext) -> None:
    """Ежемесячное пополнение текстом."""
    try:
        monthly = parse_amount(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(monthly=monthly)
    await state.set_state(InvestFlow.rate)
    await message.answer(texts.ASK_INVEST_RATE, reply_markup=quick_rates())


@router.callback_query(InvestFlow.monthly, F.data.startswith("amount:"))
async def invest_monthly_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Ежемесячное пополнение кнопкой."""
    await state.update_data(monthly=float(callback.data.split(":", 1)[1]))
    await state.set_state(InvestFlow.rate)
    await _edit(callback, texts.ASK_INVEST_RATE, quick_rates())


@router.message(InvestFlow.rate)
async def invest_rate(message: Message, state: FSMContext) -> None:
    """Ставка по накоплениям текстом."""
    try:
        rate = parse_rate(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.update_data(rate=rate)
    await state.set_state(InvestFlow.term)
    await message.answer(texts.ASK_INVEST_TERM, reply_markup=quick_terms())


@router.callback_query(InvestFlow.rate, F.data.startswith("rate:"))
async def invest_rate_button(callback: CallbackQuery, state: FSMContext) -> None:
    """Ставка по накоплениям кнопкой."""
    await state.update_data(rate=float(callback.data.split(":", 1)[1]))
    await state.set_state(InvestFlow.term)
    await _edit(callback, texts.ASK_INVEST_TERM, quick_terms())


@router.message(InvestFlow.term)
async def invest_term(
    message: Message,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Срок накоплений текстом."""
    try:
        months = parse_months(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await _invest_result(
        message,
        state,
        storage,
        months,
        message.from_user.id,
    )


@router.callback_query(InvestFlow.term, F.data.startswith("term:"))
async def invest_term_button(
    callback: CallbackQuery,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Срок накоплений кнопкой."""
    await callback.answer()
    await _invest_result(
        callback.message,
        state,
        storage,
        int(callback.data.split(":", 1)[1]),
        callback.from_user.id,
    )


async def _invest_result(
    message: Message,
    state: FSMContext,
    storage: Storage,
    months: int,
    user_id: int,
) -> None:
    """Считает накопления и отправляет ответ."""
    data = await state.get_data()
    plan = investment_plan(
        data["start"],
        data["monthly"],
        data["rate"],
        months,
    )
    title = (
        f"Накопления: {texts.money(plan.monthly_add)} ₽/мес. "
        f"на {months} мес."
    )
    await _finish(
        state,
        message,
        texts.invest_text(plan),
        title,
        storage,
        user_id,
        "invest",
    )


# ----------------------------------------------------------------------
# Конвертер
# ----------------------------------------------------------------------
async def _start_convert(
    callback: CallbackQuery,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Спрашивает сумму для перевода в рубли."""
    settings = storage.settings(callback.from_user.id)
    await state.set_state(ConvertFlow.amount)
    await state.update_data(currency=settings["currency"])
    await _edit(
        callback,
        texts.convert_prompt(settings["currency"]),
        convert_currencies(settings["currency"]),
    )


@router.callback_query(F.data.startswith("ccur:"), ConvertFlow.amount)
async def convert_currency_chosen(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Меняет валюту перевода, не выходя из конвертера."""
    code = callback.data.split(":", 1)[1]
    await state.update_data(currency=code)
    await _edit(
        callback,
        texts.convert_prompt(code),
        convert_currencies(code),
    )


@router.message(ConvertFlow.amount)
async def convert_amount_input(
    message: Message,
    state: FSMContext,
    storage: Storage,
    cbr: CbrClient,
) -> None:
    """Считает перевод по курсу ЦБ."""
    data = await state.get_data()
    code = data.get("currency", "USD")
    try:
        amount = parse_amount(message.text or "")
    except FinanceError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    try:
        board = await cbr.daily_rates()
        currency = board.rate(code)
    except CbrError as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    rub = convert_amount(amount, currency.per_unit)
    await state.clear()
    await message.answer(
        texts.convert_text(amount, code, rub, currency.per_unit),
        reply_markup=back_to_menu(),
    )


# ----------------------------------------------------------------------
# Настройки
# ----------------------------------------------------------------------
@router.callback_query(F.data == "set:currency")
async def settings_currency(callback: CallbackQuery) -> None:
    """Показывает выбор валюты."""
    await _edit(callback, "Выберите валюту для курсов:", currency_menu())


@router.callback_query(F.data == "set:reset")
async def settings_reset(
    callback: CallbackQuery,
    storage: Storage,
) -> None:
    """Сбрасывает настройки пользователя."""
    storage.reset(callback.from_user.id)
    await _edit(
        callback,
        texts.settings_text(storage.settings(callback.from_user.id)),
        settings_menu(),
    )


@router.callback_query(F.data == "set:rate")
async def settings_rate(callback: CallbackQuery, state: FSMContext) -> None:
    """Спрашивает новую ставку по умолчанию."""
    await state.set_state(SettingsFlow.rate)
    await _edit(callback, texts.ASK_SETTING_RATE, cancel_only())


@router.callback_query(F.data == "set:term")
async def settings_term(callback: CallbackQuery, state: FSMContext) -> None:
    """Спрашивает новый срок по умолчанию."""
    await state.set_state(SettingsFlow.term)
    await _edit(callback, texts.ASK_SETTING_TERM, cancel_only())


@router.message(SettingsFlow.rate)
async def settings_rate_input(
    message: Message,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Сохраняет ставку по умолчанию."""
    try:
        rate = parse_rate(message.text or "")
        storage.save_setting(message.from_user.id, "rate", str(rate))
    except (FinanceError, StorageError) as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.clear()
    await message.answer(
        texts.settings_text(storage.settings(message.from_user.id)),
        reply_markup=settings_menu(),
    )


@router.message(SettingsFlow.term)
async def settings_term_input(
    message: Message,
    state: FSMContext,
    storage: Storage,
) -> None:
    """Сохраняет срок по умолчанию."""
    try:
        months = parse_months(message.text or "")
        storage.save_setting(message.from_user.id, "term", str(months))
    except (FinanceError, StorageError) as exc:
        await message.answer(texts.error_text(str(exc)))
        return
    await state.clear()
    await message.answer(
        texts.settings_text(storage.settings(message.from_user.id)),
        reply_markup=settings_menu(),
    )


@router.callback_query(F.data.startswith("cur:"))
async def currency_chosen(
    callback: CallbackQuery,
    storage: Storage,
) -> None:
    """Запоминает выбранную валюту."""
    code = callback.data.split(":", 1)[1]
    try:
        storage.save_setting(callback.from_user.id, "currency", code)
    except StorageError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await _edit(
        callback,
        texts.settings_text(storage.settings(callback.from_user.id)),
        settings_menu(),
    )


# ----------------------------------------------------------------------
# История и всё остальное
# ----------------------------------------------------------------------
@router.message(Command("history"))
async def history(message: Message, storage: Storage) -> None:
    """Последние расчёты пользователя."""
    await message.answer(
        texts.history_text(storage.calculations(message.from_user.id)),
        reply_markup=back_to_menu(),
    )


@router.message()
async def unknown(message: Message) -> None:
    """Всё, что не подошло под другие обработчики."""
    await message.answer(texts.UNKNOWN_TEXT, reply_markup=main_menu())
