"""Сохранение и загрузка поля в JSON-файлы.

Формат файла:
{
  "version": 1,
  "width": 60,
  "height": 34,
  "rule": "B3/S23",
  "generation": 128,
  "cells": ["0100...", "..."]
}
"""

import json
from pathlib import Path

import life as life_module
from life import Life

FORMAT_VERSION = 1


class StorageError(Exception):
    """Файл не читается или не записывается."""


def save(game, path):
    """Записывает поле в файл и возвращает путь."""
    path = Path(path)
    if path.suffix.lower() != ".json":
        path = path.with_suffix(".json")
    data = {
        "version": FORMAT_VERSION,
        "width": game.width,
        "height": game.height,
        "rule": str(game.rule),
        "generation": game.generation,
        "cells": game.to_rows(),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    except OSError as exc:
        raise StorageError(
            f"Не удалось записать файл «{path.name}»: {exc}") from exc
    return path


def load(path):
    """Читает поле из файла."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise StorageError(f"Файл «{path.name}» не найден") from None
    except OSError as exc:
        raise StorageError(
            f"Не удалось прочитать файл «{path.name}»: {exc}") from exc
    except UnicodeDecodeError:
        raise StorageError(
            f"Файл «{path.name}» испорчен: это не текст UTF-8") from None

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StorageError(
            f"Файл «{path.name}» испорчен: неверный формат JSON "
            f"(строка {exc.lineno})") from exc

    if not isinstance(data, dict):
        raise StorageError(
            f"Файл «{path.name}» испорчен: ожидался объект JSON")
    for key in ("width", "height", "rule", "cells"):
        if key not in data:
            raise StorageError(
                f"Файл «{path.name}» испорчен: нет поля «{key}»")

    width, height, rows = data["width"], data["height"], data["cells"]
    if not isinstance(rows, list) or len(rows) != height:
        raise StorageError(
            f"Файл «{path.name}» испорчен: клеток не {height} строк")
    for row in rows:
        if not isinstance(row, str) or len(row) != width:
            raise StorageError(f"Файл «{path.name}» испорчен: строка поля не "
                               f"{width} символов")

    try:
        game = Life.from_rows(rows, rule=data["rule"],
                              generation=int(data.get("generation", 0)))
    except (ValueError, life_module.RuleError) as exc:
        raise StorageError(f"Файл «{path.name}» испорчен: {exc}") from exc
    return game


def list_saves(folder):
    """Список файлов сохранений в папке (по алфавиту)."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p.name for p in folder.glob("*.json"))
