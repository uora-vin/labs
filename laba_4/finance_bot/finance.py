"""Финансовые расчёты бота-калькулятора.

Модуль не знает ни про Telegram, ни про сеть: на вход подаются
числа, на выход — числа и небольшие структуры. Поэтому формулы
можно проверять отдельно от бота.

Проценты везде годовые, срок — в месяцах, ставка в формуле
переводится в месячную: r = ставка / 12 / 100.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Границы, за которыми расчёт либо теряет смысл, либо даёт
# ошибку при вводе: суммы в рублях, ставка в процентах, срок
# в месяцах.
MIN_AMOUNT = 1.0
MAX_AMOUNT = 1_000_000_000.0
MAX_RATE = 1000.0
MAX_MONTHS = 600

# Сколько строк графика платежей хранить для показа в чате.
SCHEDULE_LIMIT = 12

AMOUNT_HINT = "Сумму запишите числом, например 250000 или 1,5 млн."
RATE_HINT = "Ставку запишите числом, например 18 или 18,5."
MONTHS_HINT = "Срок запишите числом: 24, 24 мес. или 2 года."


class FinanceError(ValueError):
    """Неподходящие исходные данные: сумма, ставка или срок."""


@dataclass(frozen=True)
class Payment:
    """Одна строка графика платежей."""

    number: int
    payment: float
    interest: float
    principal: float
    balance: float


@dataclass(frozen=True)
class CreditPlan:
    """Результат расчёта кредита вместе с началом графика."""

    kind: str
    amount: float
    annual_rate: float
    months: int
    first_payment: float
    last_payment: float
    total: float
    overpay: float
    schedule: list[Payment] = field(default_factory=list)

    @property
    def schedule_is_short(self) -> bool:
        """Показан только первый кусок графика."""
        return self.months > len(self.schedule)


@dataclass(frozen=True)
class DepositPlan:
    """Результат расчёта вклада."""

    amount: float
    annual_rate: float
    months: int
    capitalized: bool
    final_amount: float
    income: float
    effective_rate: float


@dataclass(frozen=True)
class InvestmentPlan:
    """Результат расчёта накоплений с пополнениями."""

    start_amount: float
    monthly_add: float
    annual_rate: float
    months: int
    contributed: float
    final_amount: float
    income: float


# ----------------------------------------------------------------------
# Разбор ввода
# ----------------------------------------------------------------------
def _normalize(text: str) -> str:
    """Убирает пробелы и служебные символы вокруг числа."""
    raw = (text or "").strip().lower()
    for junk in (" ", "\u00a0", "₽", "руб.", "руб", "р."):
        raw = raw.replace(junk, "")
    return raw


def _check_amount(value: float) -> float:
    """Проверяет сумму и возвращает её же."""
    if value < MIN_AMOUNT:
        raise FinanceError("Сумма должна быть больше нуля.")
    if value > MAX_AMOUNT:
        raise FinanceError(
            f"Слишком большая сумма: не больше {MAX_AMOUNT:.0f}."
        )
    return value


def parse_amount(text: str) -> float:
    """Разбирает сумму: «250000», «1 000 000», «1,5 млн», «300 тыс»."""
    raw = _normalize(text)
    if not raw:
        raise FinanceError(AMOUNT_HINT)
    factor = 1.0
    for suffix, multiplier in (("млн", 1e6), ("тыс", 1e3)):
        if raw.endswith(suffix):
            raw = raw[: -len(suffix)]
            factor = multiplier
            break
    raw = raw.replace(",", ".").replace(" ", "")
    try:
        value = float(raw)
    except ValueError:
        raise FinanceError(AMOUNT_HINT) from None
    if value <= 0:
        raise FinanceError("Сумма должна быть больше нуля.")
    return _check_amount(value * factor)


def parse_rate(text: str) -> float:
    """Разбирает годовую ставку: «18», «18,5», «18%»."""
    raw = _normalize(text).replace(",", ".")
    if raw.endswith("%"):
        raw = raw[:-1]
    if not raw:
        raise FinanceError(RATE_HINT)
    try:
        value = float(raw)
    except ValueError:
        raise FinanceError(RATE_HINT) from None
    if value < 0:
        raise FinanceError("Ставка не может быть отрицательной.")
    if value > MAX_RATE:
        raise FinanceError(f"Слишком большая ставка: не больше {MAX_RATE:.0f}%.")
    return value


def parse_months(text: str) -> int:
    """Разбирает срок: «24», «24 мес», «2 года», «1 год», «5 лет»."""
    raw = _normalize(text).rstrip(".")
    factor = 1
    for suffix in ("лет", "года", "год", "г"):
        if raw.endswith(suffix):
            raw = raw[: -len(suffix)].strip()
            factor = 12
            break
    else:
        for suffix in ("месяцев", "месяца", "месяц", "мес", "м"):
            if raw.endswith(suffix):
                raw = raw[: -len(suffix)].strip()
                break
    if not raw.isdigit():
        raise FinanceError(MONTHS_HINT)
    months = int(raw) * factor
    if months < 1:
        raise FinanceError("Срок должен быть хотя бы один месяц.")
    if months > MAX_MONTHS:
        raise FinanceError(
            f"Слишком длинный срок: не больше {MAX_MONTHS} месяцев."
        )
    return months


def monthly_rate(annual_rate: float) -> float:
    """Переводит годовую ставку в месячную долю."""
    return annual_rate / 12 / 100


# ----------------------------------------------------------------------
# Кредит
# ----------------------------------------------------------------------
def annuity_payment(amount: float, annual_rate: float, months: int) -> float:
    """Считает аннуитетный платёж по формуле банка."""
    if months < 1:
        raise FinanceError("Срок должен быть хотя бы один месяц.")
    rate = monthly_rate(annual_rate)
    if rate == 0:
        return amount / months
    return amount * rate / (1 - (1 + rate) ** -months)


def _build_schedule(
    payments: list[tuple[float, float, float, float]],
) -> list[Payment]:
    """Превращает внутренние кортежи в строки графика."""
    rows: list[Payment] = []
    for number, (payment, interest, principal, balance) in enumerate(
        payments, start=1
    ):
        rows.append(
            Payment(
                number=number,
                payment=payment,
                interest=interest,
                principal=principal,
                balance=balance,
            )
        )
    return rows


def annuity_plan(amount: float, annual_rate: float, months: int) -> CreditPlan:
    """Строит график аннуитетных платежей."""
    payment = round(annuity_payment(amount, annual_rate, months), 2)
    rate = monthly_rate(annual_rate)
    balance = amount
    rows: list[tuple[float, float, float, float]] = []
    for number in range(1, months + 1):
        interest = round(balance * rate, 2)
        if number == months:
            # Последний платёж закрывает остаток с точностью до копейки.
            payment = round(balance + interest, 2)
        principal = round(payment - interest, 2)
        balance = round(balance - principal, 2)
        rows.append((payment, interest, principal, max(balance, 0.0)))
    total = round(sum(row[0] for row in rows), 2)
    return CreditPlan(
        kind="Аннуитетный",
        amount=amount,
        annual_rate=annual_rate,
        months=months,
        first_payment=rows[0][0],
        last_payment=rows[-1][0],
        total=total,
        overpay=round(total - amount, 2),
        schedule=_build_schedule(rows[:SCHEDULE_LIMIT]),
    )


def differentiated_plan(
    amount: float, annual_rate: float, months: int
) -> CreditPlan:
    """Строит график дифференцированных платежей."""
    if months < 1:
        raise FinanceError("Срок должен быть хотя бы один месяц.")
    rate = monthly_rate(annual_rate)
    principal = round(amount / months, 2)
    balance = amount
    rows: list[tuple[float, float, float, float]] = []
    for number in range(1, months + 1):
        interest = round(balance * rate, 2)
        body = principal if number < months else round(balance, 2)
        payment = round(body + interest, 2)
        balance = round(balance - body, 2)
        rows.append((payment, interest, body, max(balance, 0.0)))
    total = round(sum(row[0] for row in rows), 2)
    return CreditPlan(
        kind="Дифференцированный",
        amount=amount,
        annual_rate=annual_rate,
        months=months,
        first_payment=rows[0][0],
        last_payment=rows[-1][0],
        total=total,
        overpay=round(total - amount, 2),
        schedule=_build_schedule(rows[:SCHEDULE_LIMIT]),
    )


# ----------------------------------------------------------------------
# Вклад и накопления
# ----------------------------------------------------------------------
def deposit_plan(
    amount: float,
    annual_rate: float,
    months: int,
    capitalized: bool,
) -> DepositPlan:
    """Считает доход по вкладу с капитализацией или без неё."""
    if months < 1:
        raise FinanceError("Срок должен быть хотя бы один месяц.")
    rate = monthly_rate(annual_rate)
    if capitalized:
        final = amount * (1 + rate) ** months
    else:
        final = amount * (1 + rate * months)
    final = round(final, 2)
    income = round(final - amount, 2)
    effective = round((final / amount - 1) * 100, 2)
    return DepositPlan(
        amount=amount,
        annual_rate=annual_rate,
        months=months,
        capitalized=capitalized,
        final_amount=final,
        income=income,
        effective_rate=effective,
    )


def investment_plan(
    start_amount: float,
    monthly_add: float,
    annual_rate: float,
    months: int,
) -> InvestmentPlan:
    """Считает итог накоплений с ежемесячными пополнениями."""
    if months < 1:
        raise FinanceError("Срок должен быть хотя бы один месяц.")
    if monthly_add < 0:
        raise FinanceError("Пополнение не может быть отрицательным.")
    rate = monthly_rate(annual_rate)
    if rate == 0:
        final = start_amount + monthly_add * months
    else:
        growth = (1 + rate) ** months
        final = start_amount * growth + monthly_add * (growth - 1) / rate
    final = round(final, 2)
    contributed = round(start_amount + monthly_add * months, 2)
    return InvestmentPlan(
        start_amount=start_amount,
        monthly_add=monthly_add,
        annual_rate=annual_rate,
        months=months,
        contributed=contributed,
        final_amount=final,
        income=round(final - contributed, 2),
    )


def convert_amount(amount: float, rate: float) -> float:
    """Переводит сумму по курсу: сколько рублей за одну единицу."""
    if rate <= 0:
        raise FinanceError("Курс должен быть больше нуля.")
    return round(amount * rate, 2)


def real_yield(nominal_rate: float, inflation_rate: float) -> float:
    """Считает доходность за вычетом инфляции (формула Фишера)."""
    if inflation_rate <= -100:
        raise FinanceError("Инфляция не может быть -100% и ниже.")
    nominal = 1 + nominal_rate / 100
    real = nominal / (1 + inflation_rate / 100) - 1
    return round(real * 100, 2)
