"""Клиент API Центрального банка России.

Бот берёт из ЦБ три вещи:
- курсы валют на последнюю дату — JSON-зеркало cbr-xml-daily.ru;
- ключевую ставку — SOAP-сервис cbr.ru;
- историю курса за период — XML-сервис XML_dynamic.asp.

Ответы кэшируются на CACHE_TTL секунд, чтобы не дёргать ЦБ
на каждое сообщение. Сетевые ошибки превращаются в CbrError
с понятным пользователю текстом.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from xml.etree import ElementTree

import aiohttp

CBR_JSON_URL = "https://www.cbr-xml-daily.ru/daily_json.js"
CBR_SOAP_URL = "https://www.cbr.ru/DailyInfoWebServ/DailyInfo.asmx"
CBR_DYNAMIC_URL = "https://www.cbr.ru/scripts/XML_dynamic.asp"

CACHE_TTL = 15 * 60
NO_CONNECTION = (
    "Не удалось связаться с сервисом ЦБ. "
    "Проверьте интернет и попробуйте ещё раз."
)
BAD_ANSWER = "Сервис ЦБ вернул неожиданный ответ."

KEY_RATE_QUERY = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soap:Body>"
    '<KeyRate xmlns="http://web.cbr.ru/">'
    "<fromDate>{start}</fromDate>"
    "<ToDate>{end}</ToDate>"
    "</KeyRate>"
    "</soap:Body>"
    "</soap:Envelope>"
)


class CbrError(RuntimeError):
    """Данные ЦБ получить не удалось."""


@dataclass(frozen=True)
class CurrencyRate:
    """Курс валюты на дату: сколько рублей стоит nominal единиц."""

    code: str
    name: str
    ident: str
    nominal: int
    value: float
    previous: float

    @property
    def per_unit(self) -> float:
        """Курс за одну единицу валюты."""
        return self.value / self.nominal

    @property
    def change(self) -> float:
        """Изменение курса за день в рублях."""
        return self.per_unit - self.previous / self.nominal


@dataclass(frozen=True)
class RatesBoard:
    """Набор курсов валют на одну дату."""

    day: date
    rates: dict[str, CurrencyRate]

    def rate(self, code: str) -> CurrencyRate:
        """Возвращает курс по коду валюты или объясняет, что кода нет."""
        key = (code or "").strip().upper()
        if key in self.rates:
            return self.rates[key]
        known = ", ".join(sorted(self.rates))
        raise CbrError(f"Курса {key} нет в списке ЦБ. Доступны: {known}.")


@dataclass(frozen=True)
class KeyRate:
    """Значение ключевой ставки на дату."""

    day: date
    value: float


@dataclass(frozen=True)
class RatePoint:
    """Одна точка ряда: дата и значение."""

    day: date
    value: float


def _parse_ru_date(text: str) -> date:
    """Разбирает дату ЦБ вида 10.12.2026."""
    return datetime.strptime(text.strip(), "%d.%m.%Y").date()


class CbrClient:
    """Асинхронный клиент ЦБ с кэшем и одним повтором запроса."""

    def __init__(
        self,
        timeout: float = 15.0,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._session = session
        self._own_session = session is None
        self._cache: dict[str, tuple[float, Any]] = {}

    async def _get_session(self) -> aiohttp.ClientSession:
        """Создаёт сессию при первом запросе."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
            self._own_session = True
        return self._session

    async def close(self) -> None:
        """Закрывает сессию, если её создавал сам клиент."""
        if self._own_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def _fetch(
        self,
        url: str,
        params: dict[str, str] | None = None,
        data: str | None = None,
        headers: dict[str, str] | None = None,
        method: str = "GET",
    ) -> bytes:
        """Скачивает ответ, повторяя запрос один раз при сбое сети."""
        session = await self._get_session()
        last_error: Exception | None = None
        for attempt in (1, 2):
            try:
                async with session.request(
                    method,
                    url,
                    params=params,
                    data=data,
                    headers=headers,
                ) as response:
                    if response.status != 200:
                        raise CbrError(
                            f"Сервис ЦБ ответил кодом {response.status}."
                        )
                    return await response.read()
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                if attempt == 1:
                    await asyncio.sleep(0.7)
        raise CbrError(NO_CONNECTION) from last_error

    def _cached(self, key: str, ttl: float) -> tuple[bool, Any]:
        """Проверяет, лежит ли в кэше свежее значение."""
        found = self._cache.get(key)
        if found is None:
            return False, None
        saved_at, value = found
        if time.monotonic() - saved_at > ttl:
            return False, None
        return True, value

    def _remember(self, key: str, value: Any) -> Any:
        """Складывает значение в кэш и возвращает его."""
        self._cache[key] = (time.monotonic(), value)
        return value

    async def daily_rates(self, force: bool = False) -> RatesBoard:
        """Возвращает курсы валют на последнюю дату."""
        fresh, value = self._cached("daily", CACHE_TTL)
        if fresh and not force:
            return value
        raw = await self._fetch(CBR_JSON_URL)
        try:
            payload = json.loads(raw.decode("utf-8"))
            day = datetime.fromisoformat(
                payload["Date"].replace("Z", "+00:00")
            ).date()
            rates = {
                code: CurrencyRate(
                    code=code,
                    name=item.get("Name", code),
                    ident=str(item.get("ID", "")),
                    nominal=int(item.get("Nominal", 1)) or 1,
                    value=float(item["Value"]),
                    previous=float(item.get("Previous") or item["Value"]),
                )
                for code, item in payload["Valute"].items()
            }
        except (ValueError, KeyError, TypeError) as exc:
            raise CbrError(BAD_ANSWER) from exc
        if not rates:
            raise CbrError(BAD_ANSWER)
        return self._remember("daily", RatesBoard(day=day, rates=rates))

    async def key_rate_history(
        self,
        start: date | None = None,
        end: date | None = None,
    ) -> list[KeyRate]:
        """Возвращает историю ключевой ставки за период."""
        today = date.today()
        end = end or today
        start = start or (end - timedelta(days=45))
        key = f"key_rate:{start.isoformat()}:{end.isoformat()}"
        fresh, value = self._cached(key, CACHE_TTL)
        if fresh:
            return value
        query = KEY_RATE_QUERY.format(
            start=f"{start.isoformat()}T00:00:00",
            end=f"{end.isoformat()}T00:00:00",
        )
        raw = await self._fetch(
            CBR_SOAP_URL,
            data=query,
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": "http://web.cbr.ru/KeyRate",
            },
            method="POST",
        )
        points = self._parse_key_rate(raw)
        if not points:
            raise CbrError(BAD_ANSWER)
        return self._remember(key, points)

    @staticmethod
    def _parse_key_rate(raw: bytes) -> list[KeyRate]:
        """Достаёт из SOAP-ответа пары «дата — ставка»."""
        try:
            root = ElementTree.fromstring(raw)
        except ElementTree.ParseError as exc:
            raise CbrError(BAD_ANSWER) from exc
        points: list[KeyRate] = []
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
            if not day_text or not rate_text:
                continue
            try:
                day = datetime.fromisoformat(day_text).date()
                value = float(rate_text.replace(",", "."))
            except ValueError:
                continue
            points.append(KeyRate(day=day, value=value))
        points.sort(key=lambda item: item.day)
        return points

    async def key_rate_now(self) -> KeyRate:
        """Возвращает действующую ключевую ставку."""
        history = await self.key_rate_history()
        if not history:
            raise CbrError(BAD_ANSWER)
        return history[-1]

    async def history(
        self,
        code: str,
        start: date,
        end: date,
    ) -> list[RatePoint]:
        """Возвращает ряд курса валюты за период (для отчёта)."""
        key = f"history:{code}:{start.isoformat()}:{end.isoformat()}"
        fresh, value = self._cached(key, 6 * 60 * 60)
        if fresh:
            return value
        board = await self.daily_rates()
        currency = board.rate(code)
        if not currency.ident:
            raise CbrError(f"У валюты {currency.code} нет кода ЦБ для ряда.")
        params = {
            "date_req1": start.strftime("%d/%m/%Y"),
            "date_req2": end.strftime("%d/%m/%Y"),
            "VAL_NM_RQ": currency.ident,
        }
        raw = await self._fetch(CBR_DYNAMIC_URL, params=params)
        points = self._parse_history(raw, currency.nominal)
        if not points:
            raise CbrError(BAD_ANSWER)
        return self._remember(key, points)

    @staticmethod
    def _parse_history(raw: bytes, nominal: int) -> list[RatePoint]:
        """Разбирает XML с рядами курсов из XML_dynamic.asp."""
        try:
            root = ElementTree.fromstring(raw.decode("windows-1251"))
        except (ElementTree.ParseError, UnicodeDecodeError) as exc:
            raise CbrError(BAD_ANSWER) from exc
        points: list[RatePoint] = []
        for record in root.iter("Record"):
            day_text = record.get("Date", "")
            value_text = ""
            for child in record:
                if child.tag == "Value":
                    value_text = (child.text or "").strip()
            if not day_text or not value_text:
                continue
            try:
                day = _parse_ru_date(day_text)
                value = float(value_text.replace(",", "."))
            except ValueError:
                continue
            points.append(RatePoint(day=day, value=value / nominal))
        points.sort(key=lambda item: item.day)
        return points
