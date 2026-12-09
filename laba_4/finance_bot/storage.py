"""Хранилище пользовательских настроек и истории расчётов.

Данные лежат в SQLite-файле рядом с ботом: таблица settings
хранит настройки по парам «ключ — значение», таблица
calculations — последние расчёты для команды /history.

Хранилище ничего не знает про Telegram: на вход приходит
числовой ID пользователя.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

DB_NAME = "bot.sqlite3"

# Значения по умолчанию: их видит новый пользователь.
DEFAULT_SETTINGS = {
    "currency": "USD",
    "rate": "18.0",
    "term": "12",
    "capitalized": "1",
}

# Какие значения допустимы для каждой настройки.
CURRENCIES = ("USD", "EUR", "CNY")
MIN_TERM = 1
MAX_TERM = 600
MAX_RATE = 1000.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    user_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (user_id, key)
);
CREATE TABLE IF NOT EXISTS calculations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class StorageError(RuntimeError):
    """Хранилище не смогло прочитать или записать данные."""


class Storage:
    """Настройки и история расчётов в одном SQLite-файле."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else Path(__file__).with_name(DB_NAME)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(self.path)
            self._conn.row_factory = sqlite3.Row
            self._conn.executescript(SCHEMA)
            self._conn.commit()
        except sqlite3.Error as exc:
            raise StorageError(
                f"Не удалось открыть базу {self.path}: {exc}"
            ) from exc

    def close(self) -> None:
        """Закрывает соединение с базой."""
        self._conn.close()

    # ------------------------------------------------------------------
    # Настройки
    # ------------------------------------------------------------------
    def settings(self, user_id: int) -> dict[str, str]:
        """Возвращает настройки пользователя с подставленными умолчаниями."""
        values = dict(DEFAULT_SETTINGS)
        try:
            rows = self._conn.execute(
                "SELECT key, value FROM settings WHERE user_id = ?",
                (user_id,),
            ).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"Не удалось прочитать настройки: {exc}") from exc
        for row in rows:
            if row["key"] in DEFAULT_SETTINGS:
                values[row["key"]] = row["value"]
        return values

    def save_setting(self, user_id: int, key: str, value: str) -> None:
        """Проверяет и сохраняет одну настройку."""
        key, value = self._check_setting(key, value)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO settings (user_id, key, value) "
                    "VALUES (?, ?, ?) "
                    "ON CONFLICT(user_id, key) DO UPDATE SET value = ?",
                    (user_id, key, value, value),
                )
        except sqlite3.Error as exc:
            raise StorageError(f"Не удалось сохранить настройку: {exc}") from exc

    def reset(self, user_id: int) -> None:
        """Возвращает настройки пользователя к значениям по умолчанию."""
        try:
            with self._conn:
                self._conn.execute(
                    "DELETE FROM settings WHERE user_id = ?",
                    (user_id,),
                )
        except sqlite3.Error as exc:
            raise StorageError(f"Не удалось сбросить настройки: {exc}") from exc

    @staticmethod
    def _check_setting(key: str, value: str) -> tuple[str, str]:
        """Приводит значение настройки к допустимому виду."""
        if key not in DEFAULT_SETTINGS:
            raise StorageError(f"Неизвестная настройка: {key}.")
        text = str(value).strip()
        if key == "currency":
            code = text.upper()
            if code not in CURRENCIES:
                raise StorageError(
                    f"Валюта должна быть одной из: {', '.join(CURRENCIES)}."
                )
            return key, code
        if key == "rate":
            try:
                number = float(text.replace(",", "."))
            except ValueError:
                raise StorageError("Ставка должна быть числом.") from None
            if not 0 <= number <= MAX_RATE:
                raise StorageError(
                    f"Ставка должна быть от 0 до {MAX_RATE:.0f}%."
                )
            return key, f"{number:g}"
        if key == "term":
            if not text.isdigit():
                raise StorageError("Срок должен быть целым числом месяцев.")
            months = int(text)
            if not MIN_TERM <= months <= MAX_TERM:
                raise StorageError(
                    f"Срок должен быть от {MIN_TERM} до {MAX_TERM} месяцев."
                )
            return key, str(months)
        if key == "capitalized":
            if text.casefold() in {"1", "true", "да", "yes"}:
                return key, "1"
            if text.casefold() in {"0", "false", "нет", "no"}:
                return key, "0"
            raise StorageError("Капитализация — это «да» или «нет».")
        raise StorageError(f"Настройка {key} не поддерживается.")

    # ------------------------------------------------------------------
    # История расчётов
    # ------------------------------------------------------------------
    def add_calculation(
        self,
        user_id: int,
        kind: str,
        title: str,
    ) -> None:
        """Запоминает, что пользователь сделал расчёт."""
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO calculations (user_id, kind, title, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        user_id,
                        kind,
                        title[:200],
                        datetime.now().isoformat(timespec="minutes"),
                    ),
                )
        except sqlite3.Error as exc:
            raise StorageError(f"Не удалось записать расчёт: {exc}") from exc

    def calculations(
        self,
        user_id: int,
        limit: int = 5,
    ) -> list[dict[str, str]]:
        """Возвращает последние расчёты пользователя."""
        try:
            rows = self._conn.execute(
                "SELECT kind, title, created_at FROM calculations "
                "WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"Не удалось прочитать историю: {exc}") from exc
        return [dict(row) for row in rows]
