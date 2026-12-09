"""Сбор датасета из открытых данных Банка России.

Скрипт берёт два показателя:
* ключевую ставку — через SOAP-сервис DailyInfo;
* курсы доллара и евро — через XML_dynamic.asp.

Оба ряда сводятся к одной таблице по дням: date, key_rate, usd, eur.
Значения на выходные и праздники берутся с предыдущего дня, потому что
официальный курс и ставка действуют до следующего изменения.

Запуск:  python collect_data.py
Результат: data/cbr.csv
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT = DATA_DIR / "cbr.csv"

START = date(2020, 1, 1)
END = date.today()

SOAP_URL = "https://www.cbr.ru/DailyInfoWebServ/DailyInfo.asmx"
DYNAMIC_URL = "https://www.cbr.ru/scripts/XML_dynamic.asp"
SOAP_ACTION = "http://web.cbr.ru/KeyRate"

# Идентификаторы валют в справочнике ЦБ.
CURRENCIES = {"usd": "R01235", "eur": "R01239"}

SOAP_QUERY = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soap:Body>"
    '<KeyRate xmlns="http://web.cbr.ru/">'
    "<fromDate>{start}T00:00:00</fromDate>"
    "<ToDate>{end}T00:00:00</ToDate>"
    "</KeyRate>"
    "</soap:Body>"
    "</soap:Envelope>"
)


def load_bytes(url: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
    """Скачивает ответ сервера целиком."""
    request = Request(url, data=data, headers=headers or {})
    with urlopen(request, timeout=60) as response:
        return response.read()


def parse_ru_date(text: str) -> date:
    """Разбирает дату вида 01.01.2020."""
    day, month, year = text.strip().split(".")
    return date(int(year), int(month), int(day))


def key_rate_history(start: date, end: date) -> dict[date, float]:
    """Возвращает даты изменения ключевой ставки и сами ставки."""
    query = SOAP_QUERY.format(
        start=start.isoformat(),
        end=end.isoformat(),
    ).encode("utf-8")
    raw = load_bytes(
        SOAP_URL,
        data=query,
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": SOAP_ACTION,
        },
    )
    root = ElementTree.fromstring(raw)
    result: dict[date, float] = {}
    for node in root.iter():
        if not node.tag.endswith("KR"):
            continue
        day_text = ""
        rate_text = ""
        for child in node:
            if child.tag.endswith("DT"):
                day_text = (child.text or "").strip()
            elif child.tag.endswith("Rate"):
                rate_text = (child.text or "").strip()
        if day_text and rate_text:
            day = datetime.fromisoformat(day_text).date()
            result[day] = float(rate_text.replace(",", "."))
    return result


def currency_history(ident: str, start: date, end: date) -> dict[date, float]:
    """Возвращает официальные курсы валюты по рабочим дням."""
    params = urlencode(
        {
            "date_req1": start.strftime("%d/%m/%Y"),
            "date_req2": end.strftime("%d/%m/%Y"),
            "VAL_NM_RQ": ident,
        }
    )
    raw = load_bytes(f"{DYNAMIC_URL}?{params}")
    root = ElementTree.fromstring(raw.decode("windows-1251"))
    result: dict[date, float] = {}
    for record in root.iter("Record"):
        day_text = record.get("Date", "")
        value_text = ""
        for child in record:
            if child.tag == "Value":
                value_text = (child.text or "").strip()
        if not day_text or not value_text:
            continue
        day = parse_ru_date(day_text)
        nominal = int(record.get("Nominal", "1"))
        result[day] = float(value_text.replace(",", ".")) / nominal
    return result


def fill_days(start: date, end: date, points: dict[date, float]) -> dict[date, float]:
    """Растягивает редкий ряд на все дни периода вперёд."""
    filled: dict[date, float] = {}
    current: float | None = None
    day = start
    while day <= end:
        if day in points:
            current = points[day]
        if current is not None:
            filled[day] = current
        day += timedelta(days=1)
    return filled


def main() -> None:
    """Собирает данные и сохраняет их в CSV."""
    fetch_start = START - timedelta(days=30)
    print(f"Период: {START} - {END}")
    print("Запрашиваю ключевую ставку...")
    rates = key_rate_history(fetch_start, END)
    print(f"  изменений ставки: {len(rates)}")

    currencies: dict[str, dict[date, float]] = {}
    for code, ident in CURRENCIES.items():
        print(f"Запрашиваю курс {code.upper()}...")
        currencies[code] = currency_history(ident, fetch_start, END)
        print(f"  рабочих дней с курсом: {len(currencies[code])}")

    key_series = fill_days(fetch_start, END, rates)
    usd_series = fill_days(fetch_start, END, currencies["usd"])
    eur_series = fill_days(fetch_start, END, currencies["eur"])

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rows = 0
    with OUTPUT.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(["date", "key_rate", "usd", "eur"])
        day = START
        while day <= END:
            if day in key_series and day in usd_series and day in eur_series:
                writer.writerow(
                    [
                        day.isoformat(),
                        f"{key_series[day]:.2f}",
                        f"{usd_series[day]:.4f}",
                        f"{eur_series[day]:.4f}",
                    ]
                )
                rows += 1
            day += timedelta(days=1)

    print(f"Готово: {OUTPUT} ({rows} строк)")
    print(f"Ставка в начале периода: {key_series[START]:.2f}%")
    print(f"Ставка в конце периода: {key_series[END]:.2f}%")
    print(f"USD в начале: {usd_series[START]:.2f}, в конце: {usd_series[END]:.2f}")
    print(f"EUR в начале: {eur_series[START]:.2f}, в конце: {eur_series[END]:.2f}")


if __name__ == "__main__":
    main()
