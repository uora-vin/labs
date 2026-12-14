"""Клавиатуры бота.

Все кнопки — инлайн, callback-данные короткие и состоят из
двух частей: «действие:значение». Обработчики разбирают их
фильтрами aiogram.
"""

from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

CREDIT_KINDS = (
    ("kind:annuity", "Аннуитетный"),
    ("kind:diff", "Дифференцированный"),
)

QUICK_AMOUNTS = (
    ("amount:100000", "100 тыс"),
    ("amount:500000", "500 тыс"),
    ("amount:1000000", "1 млн"),
    ("amount:3000000", "3 млн"),
)

QUICK_TERMS = (
    ("term:6", "6 мес."),
    ("term:12", "1 год"),
    ("term:24", "2 года"),
    ("term:36", "3 года"),
    ("term:60", "5 лет"),
)

QUICK_RATES = (
    ("rate:10", "10%"),
    ("rate:15", "15%"),
    ("rate:18", "18%"),
    ("rate:22", "22%"),
)

CURRENCIES = (
    ("cur:USD", "USD"),
    ("cur:EUR", "EUR"),
    ("cur:CNY", "CNY"),
    ("cur:GBP", "GBP"),
    ("cur:JPY", "JPY"),
    ("cur:CHF", "CHF"),
    ("cur:TRY", "TRY"),
    ("cur:KZT", "KZT"),
    ("cur:BYN", "BYN"),
)

# Валюты, которые бот показывает в сводке курсов: их же можно
# выбрать для конвертера и настроек.
RATE_CODES = tuple(code for _, code in CURRENCIES)


def main_menu() -> InlineKeyboardMarkup:
    """Главное меню: разделы калькулятора."""
    builder = InlineKeyboardBuilder()
    for data, title in (
        ("menu:credit", "Кредит"),
        ("menu:deposit", "Вклад"),
        ("menu:invest", "Накопления"),
        ("menu:rates", "Курсы ЦБ"),
        ("menu:convert", "Конвертер"),
        ("menu:settings", "Настройки"),
        ("menu:history", "История"),
        ("menu:help", "Помощь"),
    ):
        builder.button(text=title, callback_data=data)
    builder.adjust(2, 2, 2, 2)
    return builder.as_markup()


def credit_kinds() -> InlineKeyboardMarkup:
    """Выбор вида платежа по кредиту."""
    builder = InlineKeyboardBuilder()
    for data, title in CREDIT_KINDS:
        builder.button(text=title, callback_data=data)
    builder.button(text="Назад", callback_data="back:menu")
    builder.adjust(1, 1, 1)
    return builder.as_markup()


def quick_amounts() -> InlineKeyboardMarkup:
    """Готовые суммы, чтобы не набирать вручную."""
    builder = InlineKeyboardBuilder()
    for data, title in QUICK_AMOUNTS:
        builder.button(text=title, callback_data=data)
    builder.button(text="Отмена", callback_data="back:cancel")
    builder.adjust(2, 2, 1)
    return builder.as_markup()


def quick_terms() -> InlineKeyboardMarkup:
    """Готовые сроки."""
    builder = InlineKeyboardBuilder()
    for data, title in QUICK_TERMS:
        builder.button(text=title, callback_data=data)
    builder.button(text="Отмена", callback_data="back:cancel")
    builder.adjust(3, 2, 1)
    return builder.as_markup()


def quick_rates() -> InlineKeyboardMarkup:
    """Типичные ставки."""
    builder = InlineKeyboardBuilder()
    for data, title in QUICK_RATES:
        builder.button(text=title, callback_data=data)
    builder.button(text="Отмена", callback_data="back:cancel")
    builder.adjust(2, 2, 1)
    return builder.as_markup()


def capitalization() -> InlineKeyboardMarkup:
    """Вопрос про капитализацию процентов."""
    builder = InlineKeyboardBuilder()
    builder.button(text="С капитализацией", callback_data="cap:1")
    builder.button(text="Без капитализации", callback_data="cap:0")
    builder.button(text="Отмена", callback_data="back:cancel")
    builder.adjust(1, 1, 1)
    return builder.as_markup()


def currency_menu() -> InlineKeyboardMarkup:
    """Валюта для курсов ЦБ и настроек."""
    builder = InlineKeyboardBuilder()
    for data, title in CURRENCIES:
        builder.button(text=title, callback_data=data)
    builder.button(text="Назад", callback_data="back:menu")
    builder.adjust(3, 3, 3, 1)
    return builder.as_markup()


def rates_menu() -> InlineKeyboardMarkup:
    """Экран курсов: валюты, график и возврат в меню."""
    builder = InlineKeyboardBuilder()
    for data, title in CURRENCIES:
        builder.button(text=title, callback_data=data)
    builder.button(text="📈 График за год", callback_data="chart:show")
    builder.button(text="В меню", callback_data="back:menu")
    builder.adjust(3, 3, 3, 1, 1)
    return builder.as_markup()


def convert_currencies(current: str) -> InlineKeyboardMarkup:
    """Выбор валюты прямо в конвертере.

    Текущая валюта помечена точкой, чтобы было видно, в чём
    считается перевод. Настройки задают только валюту по умолчанию.
    """
    builder = InlineKeyboardBuilder()
    for data, code in CURRENCIES:
        title = f"• {code}" if code == current else code
        builder.button(text=title, callback_data=f"ccur:{code}")
    builder.button(text="Отмена", callback_data="back:cancel")
    builder.adjust(3, 3, 3, 1)
    return builder.as_markup()


def settings_menu() -> InlineKeyboardMarkup:
    """Раздел настроек."""
    builder = InlineKeyboardBuilder()
    builder.button(text="Валюта", callback_data="set:currency")
    builder.button(text="Ставка", callback_data="set:rate")
    builder.button(text="Срок", callback_data="set:term")
    builder.button(text="Сбросить", callback_data="set:reset")
    builder.button(text="В меню", callback_data="back:menu")
    builder.adjust(3, 1, 1)
    return builder.as_markup()


def back_to_menu() -> InlineKeyboardMarkup:
    """Одна кнопка возврата в меню."""
    builder = InlineKeyboardBuilder()
    builder.button(text="В меню", callback_data="back:menu")
    return builder.as_markup()


def cancel_only() -> InlineKeyboardMarkup:
    """Одна кнопка отмены для шагов ввода."""
    builder = InlineKeyboardBuilder()
    builder.button(text="Отмена", callback_data="back:cancel")
    return builder.as_markup()
