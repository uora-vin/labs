"""Тексты сообщений и форматирование чисел.

Весь текст бота собран здесь, чтобы в обработчиках осталась
только логика. Сообщения размечены HTML: Telegram показывает
жирный шрифт и моноширинный график.
"""

from __future__ import annotations

from datetime import date

from cbr import KeyRate, RatesBoard
from finance import CreditPlan, DepositPlan, InvestmentPlan
from keyboards import RATE_CODES

RUB = "₽"
CURRENCY_SIGNS = {
    "USD": "$",
    "EUR": "€",
    "CNY": "¥",
    "GBP": "£",
    "JPY": "¥",
    "CHF": "₣",
    "TRY": "₺",
    "KZT": "₸",
    "BYN": "Br",
    "RUB": RUB,
}

BOT_DESCRIPTION = (
    "Финансовый калькулятор: кредиты, вклады и накопления, конвертер "
    "по курсу ЦБ и ключевая ставка. Курсы берутся из API Банка России, "
    "настройки сохраняются, суммы и сроки понимаются в разных форматах."
)
BOT_SHORT_DESCRIPTION = (
    "Кредиты, вклады, накопления и курсы ЦБ по данным Банка России."
)

HELP_TEXT = """<b>Как пользоваться</b>

/start — главное меню
/rates — курсы ЦБ и ключевая ставка
/chart — график ставки и курсов за год
/settings — настройки по умолчанию
/history — последние расчёты
/cancel — прервать ввод

Числа можно писать по-разному: <code>250000</code>,
<code>1 000 000</code>, <code>1,5 млн</code>, <code>300 тыс</code>.
Ставку — как <code>18</code> или <code>18,5%</code>."""


def money(value: float) -> str:
    """Форматирует сумму: 1 234 567,89."""
    text = f"{value:,.2f}"
    return text.replace(",", " ").replace(".", ",")


def percent(value: float, digits: int = 2) -> str:
    """Форматирует проценты с запятой: 18,00."""
    return f"{value:.{digits}f}".replace(".", ",")


def _signed(value: float) -> str:
    """Изменение курса за день: +0,69 или -0,11."""
    return f"{value:+.2f}".replace(".", ",")


def months_text(months: int) -> str:
    """Пишет срок словами: 12 месяцев (1 год)."""
    if months % 12 == 0:
        years = months // 12
        word = "год" if years == 1 else ("года" if years < 5 else "лет")
        return f"{months} мес. ({years} {word})"
    return f"{months} мес."


def date_text(day: date) -> str:
    """Форматирует дату как 10.12.2026."""
    return day.strftime("%d.%m.%Y")


def minutes_text(stamp: str) -> str:
    """Превращает ISO-время из базы в «10.12.2026 14:05»."""
    try:
        return stamp.replace("-", ".").replace("T", " ")
    except AttributeError:
        return str(stamp)


def start_text(settings: dict[str, str]) -> str:
    """Приветствие с настройками: одно сообщение вместо двух."""
    currency = settings.get("currency", "USD")
    rate = percent(float(settings.get("rate", 18)))
    term = settings.get("term", 12)
    return (
        "🟢 <b>Финансовый калькулятор</b>\n\n"
        "Считаю кредиты, вклады и накопления, показываю "
        "курсы валют и ключевую ставку ЦБ.\n\n"
        f"Настройки: валюта {currency}, ставка {rate}%, "
        f"срок {term} мес. Их можно поменять в «Настройках».\n\n"
        "Выберите раздел на клавиатуре или откройте /help."
    )


def menu_text(settings: dict[str, str]) -> str:
    """Главное меню с текущими настройками."""
    currency = settings.get("currency", "USD")
    return (
        "🟢 <b>Что посчитаем?</b>\n\n"
        f"Настройки: валюта {currency}, "
        f"ставка {percent(float(settings.get('rate', 18)))}%, "
        f"срок {settings.get('term', 12)} мес.\n"
        "Их можно поменять в разделе «Настройки»."
    )


def rates_text(board: RatesBoard, key_rate: KeyRate) -> str:
    """Курсы валют и ключевая ставка."""
    lines = [f"🟢 <b>ЦБ РФ на {date_text(board.day)}</b>", ""]
    for code in RATE_CODES:
        currency = board.rates.get(code)
        if currency is None:
            continue
        sign = CURRENCY_SIGNS.get(code, "")
        lines.append(
            f"{code}: <b>{money(currency.per_unit)}</b> {RUB} "
            f"за 1 {sign} ({_signed(currency.change)} за день)"
        )
    lines.append("")
    lines.append(
        f"💚 Ключевая ставка: <b>{percent(key_rate.value)}%</b> "
        f"с {date_text(key_rate.day)}"
    )
    lines.append("")
    lines.append("<i>Данные получены по API ЦБ РФ.</i>")
    return "\n".join(lines)


CHART_EMPTY = (
    "ЦБ не отдал курс за прошлый год, график не построить. "
    "Попробуйте позже."
)


def chart_caption(start: date, end: date) -> str:
    """Подпись к графику ставки и курсов."""
    return (
        "🟢 <b>Ключевая ставка и курсы валют</b>\n"
        f"{date_text(start)} — {date_text(end)}\n\n"
        "Зелёная линия — ключевая ставка (слева), "
        "тёмная и синяя — курсы USD и EUR (справа).\n"
        "<i>Построено по данным API ЦБ, картинка собрана "
        "в памяти бота.</i>"
    )


def credit_text(plan: CreditPlan) -> str:
    """Результат расчёта кредита и начало графика."""
    lines = [
        f"🟢 <b>Кредит, {plan.kind.lower()} платёж</b>",
        "",
        f"Сумма: {money(plan.amount)} {RUB}",
        f"Ставка: {percent(plan.annual_rate)}% годовых",
        f"Срок: {months_text(plan.months)}",
        "",
    ]
    if plan.kind == "Аннуитетный":
        payment = money(plan.first_payment)
        lines.append(f"Платёж каждый месяц: <b>{payment}</b> {RUB}")
    else:
        lines.append(
            f"Платёж: <b>{money(plan.first_payment)}</b> {RUB} в первом "
            f"месяце, к концу — {money(plan.last_payment)} {RUB}"
        )
    overpay = f"Переплата: <b>{money(plan.overpay)}</b> {RUB}"
    lines.extend(
        [
            f"💰 Всего выплат: <b>{money(plan.total)}</b> {RUB}",
            overpay,
        ]
    )
    lines.extend(["", "🟢 <b>График платежей</b>"])
    for row in plan.schedule[:6]:
        lines.append(
            f"{row.number}. {money(row.payment)} {RUB} — "
            f"проценты {money(row.interest)}, долг {money(row.principal)}"
        )
    if plan.schedule_is_short:
        lines.append("...")
        lines.append(
            f"<i>В сообщении — первые 6 платежей из {plan.months}.</i>"
        )
    return "\n".join(lines)


def deposit_text(plan: DepositPlan) -> str:
    """Результат расчёта вклада."""
    capital = "да" if plan.capitalized else "нет"
    lines = [
        "🟢 <b>Вклад</b>",
        "",
        f"Сумма: {money(plan.amount)} {RUB}",
        f"Ставка: {percent(plan.annual_rate)}% годовых",
        f"Срок: {months_text(plan.months)}",
        f"Капитализация процентов: {capital}",
        "",
        f"💰 Итог: <b>{money(plan.final_amount)}</b> {RUB}",
        f"Доход: {money(plan.income)} {RUB} "
        f"({percent(plan.effective_rate)}% за срок)",
    ]
    if plan.capitalized:
        lines.append(
            "<i>Капитализация: проценты каждый месяц добавляются к вкладу.</i>"
        )
    else:
        lines.append(
            "<i>Без капитализации проценты платят в конце срока.</i>"
        )
    return "\n".join(lines)


def invest_text(plan: InvestmentPlan) -> str:
    """Результат расчёта накоплений с пополнениями."""
    lines = [
        "🟢 <b>Накопления с пополнениями</b>",
        "",
        f"Стартовый взнос: {money(plan.start_amount)} {RUB}",
        f"Каждый месяц: {money(plan.monthly_add)} {RUB}",
        f"Ставка: {percent(plan.annual_rate)}% годовых",
        f"Срок: {months_text(plan.months)}",
        "",
        f"Вложено всего: {money(plan.contributed)} {RUB}",
        f"💰 Итог: <b>{money(plan.final_amount)}</b> {RUB}",
        f"Доход: {money(plan.income)} {RUB}",
    ]
    return "\n".join(lines)


def convert_text(
    amount: float,
    code: str,
    rub: float,
    rate: float,
) -> str:
    """Результат конвертации по курсу ЦБ."""
    return (
        "🟢 <b>Конвертация по курсу ЦБ</b>\n\n"
        f"💰 {money(amount)} {code} = <b>{money(rub)}</b> {RUB}\n"
        f"Курс: {money(rate)} {RUB} за 1 {CURRENCY_SIGNS.get(code, code)}"
    )


def settings_text(settings: dict[str, str]) -> str:
    """Текущие настройки пользователя."""
    capital = "да" if settings.get("capitalized") == "1" else "нет"
    return (
        "🟢 <b>Настройки</b>\n\n"
        f"Валюта для курсов: {settings.get('currency', 'USD')}\n"
        f"Ставка по умолчанию: {percent(float(settings.get('rate', 18)))}%\n"
        f"Срок по умолчанию: {settings.get('term', 12)} мес.\n"
        f"Капитализация у вклада: {capital}\n\n"
        "Значения подставляются в новые расчёты."
    )


def history_text(items: list[dict[str, str]]) -> str:
    """История расчётов пользователя."""
    if not items:
        return (
            "🟢 <b>История пуста</b>\n\nСделайте первый расчёт, "
            "и он появится здесь."
        )
    lines = ["🟢 <b>Последние расчёты</b>", ""]
    for item in items:
        lines.append(
            f"{minutes_text(item['created_at'])} — {item['title']}"
        )
    return "\n".join(lines)


ASK_CREDIT_AMOUNT = (
    "Сумма кредита. Введите число — например, <code>500000</code> "
    "или <code>1,5 млн</code> — либо выберите кнопку:"
)
ASK_CREDIT_RATE = (
    "Ставка по кредиту в процентах годовых. Можно писать "
    "<code>18</code>, <code>18,5</code> или <code>18,5%</code>:"
)
ASK_CREDIT_TERM = (
    "Срок кредита в месяцах. Например, <code>24</code> "
    "или <code>2 года</code>:"
)
ASK_DEPOSIT_AMOUNT = (
    "Сумма вклада. Введите число или выберите кнопку:"
)
ASK_DEPOSIT_RATE = (
    "Ставка по вкладу, % годовых:"
)
ASK_DEPOSIT_TERM = (
    "Срок вклада в месяцах:"
)
ASK_CAPITALIZATION = (
    "Проценты каждый месяц добавляются к вкладу?"
)
ASK_INVEST_START = (
    "Сколько уже накоплено? Если начинаете с нуля, введите "
    "<code>0</code> — или выберите кнопку:"
)
ASK_INVEST_MONTHLY = (
    "Сколько будете откладывать каждый месяц?"
)
ASK_INVEST_RATE = (
    "Ставка по накоплениям, % годовых:"
)
ASK_INVEST_TERM = (
    "Срок накоплений в месяцах:"
)
ASK_SETTING_RATE = "Новая ставка по умолчанию, % годовых:"
ASK_SETTING_TERM = "Новый срок по умолчанию в месяцах:"
CANCELLED_TEXT = "Ввод прерван. Что делаем дальше?"
UNKNOWN_TEXT = (
    "Не понял сообщение. Откройте меню или посмотрите /help."
)


def convert_prompt(currency: str) -> str:
    """Вопрос о сумме конвертации для выбранной валюты."""
    sign = CURRENCY_SIGNS.get(currency, currency)
    return (
        f"Сколько {currency} ({sign}) перевести в рубли?\n"
        "Валюту можно поменять кнопками ниже. "
        "Сумму пишите как <code>100</code> или <code>1,5 тыс</code>:"
    )


def error_text(message: str) -> str:
    """Оформляет понятную ошибку вместо стектрейса."""
    return f"⚠️ {message}"
