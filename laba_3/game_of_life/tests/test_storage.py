"""Тесты сохранения и загрузки поля."""

import json

import pytest

from life import Life
from patterns import place
from storage import StorageError, list_saves, load, save


def make_game():
    game = Life(12, 10)
    place(game, "Глайдер", 2, 2)
    game.step()
    return game


def test_save_and_load_roundtrip(tmp_path):
    game = make_game()
    path = save(game, tmp_path / "field.json")
    assert path.exists()

    again = load(path)
    assert again.to_rows() == game.to_rows()
    assert again.rule == game.rule
    assert (again.width, again.height) == (game.width, game.height)
    assert again.generation == game.generation


def test_save_adds_extension(tmp_path):
    path = save(make_game(), tmp_path / "glider")
    assert path.name == "glider.json"


def test_save_creates_folder(tmp_path):
    path = save(make_game(), tmp_path / "saves" / "field.json")
    assert path.exists()


def test_file_content_is_readable(tmp_path):
    path = save(make_game(), tmp_path / "field.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["width"] == 12
    assert data["height"] == 10
    assert data["rule"] == "B3/S23"
    assert len(data["cells"]) == 10
    assert set("".join(data["cells"])) <= {"0", "1"}


def test_load_missing_file(tmp_path):
    with pytest.raises(StorageError) as error:
        load(tmp_path / "нет_такого.json")
    assert "не найден" in str(error.value)


def test_load_broken_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{это не json", encoding="utf-8")
    with pytest.raises(StorageError) as error:
        load(path)
    assert "JSON" in str(error.value)


def test_load_without_key(tmp_path):
    path = tmp_path / "short.json"
    path.write_text(json.dumps({"width": 5, "height": 5}), encoding="utf-8")
    with pytest.raises(StorageError) as error:
        load(path)
    assert "нет поля" in str(error.value)


def test_load_wrong_rows(tmp_path):
    path = tmp_path / "rows.json"
    data = {"width": 3, "height": 5, "rule": "B3/S23", "cells": ["010"]}
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(StorageError) as error:
        load(path)
    assert "строк" in str(error.value)


def test_load_wrong_width(tmp_path):
    path = tmp_path / "width.json"
    data = {"width": 3, "height": 5, "rule": "B3/S23",
            "cells": ["010", "01", "010", "010", "010"]}
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(StorageError) as error:
        load(path)
    assert "символов" in str(error.value)


def test_load_bad_symbol(tmp_path):
    path = tmp_path / "symbol.json"
    data = {"width": 5, "height": 5, "rule": "B3/S23",
            "cells": ["01010", "0x010", "01010", "01010", "01010"]}
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(StorageError) as error:
        load(path)
    assert "символ" in str(error.value)


def test_load_bad_rule(tmp_path):
    path = tmp_path / "rule.json"
    data = {"width": 5, "height": 5, "rule": "23/3", "cells": ["01010"] * 5}
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(StorageError) as error:
        load(path)
    assert "B3/S23" in str(error.value)


def test_load_huge_size(tmp_path):
    path = tmp_path / "huge.json"
    data = {"width": 500, "height": 5, "rule": "B3/S23",
            "cells": ["1" * 500] * 5}
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(StorageError) as error:
        load(path)
    assert "ширина" in str(error.value).lower()


def test_list_saves(tmp_path):
    save(Life(6, 6), tmp_path / "b.json")
    save(Life(6, 6), tmp_path / "a.json")
    (tmp_path / "note.txt").write_text("не сохранение", encoding="utf-8")
    assert list_saves(tmp_path) == ["a.json", "b.json"]
    assert list_saves(tmp_path / "нет") == []
