"""Тесты модели игры «Жизнь»."""

import pytest

from life import Life, Rule, RuleError, check_size
from patterns import cells, names, place, size


def test_empty_field_is_stable():
    game = Life(10, 10)
    assert game.population() == 0
    game.step()
    assert game.population() == 0
    assert game.generation == 1


def test_block_does_not_change():
    game = Life(10, 10)
    for x, y in ((2, 2), (3, 2), (2, 3), (3, 3)):
        game.set_cell(x, y)
    before = game.to_rows()
    game.step()
    assert game.to_rows() == before


def test_blinker_period_two():
    game = Life(10, 10)
    for x in range(2, 5):
        game.set_cell(x, 2)
    horizontal = game.to_rows()
    game.step()
    vertical = game.to_rows()
    assert vertical != horizontal
    game.step()
    assert game.to_rows() == horizontal
    assert game.population() == 3


def test_glider_moves_by_one_cell():
    """Глайдер за 4 поколения сдвигается на (1, 1)."""
    game = Life(12, 12)
    place(game, "Глайдер", 1, 1)
    start = [(x, y) for y in range(12) for x in range(12) if game.is_alive(x, y)]
    for _ in range(4):
        game.step()
    moved = [(x, y) for y in range(12) for x in range(12) if game.is_alive(x, y)]
    assert sorted((x - 1, y - 1) for x, y in moved) == sorted(start)


def test_rule_parsing():
    rule = Rule("B36/S23")
    assert rule.born == frozenset({3, 6})
    assert rule.survive == frozenset({2, 3})
    assert str(rule) == "B36/S23"
    assert str(Rule("b3/s23")) == "B3/S23"


@pytest.mark.parametrize("text", ["", "B3", "3/23", "B3/S", "B9/S23", "B3/S2x"])
def test_bad_rules(text):
    with pytest.raises(RuleError):
        Rule(text)


def test_rule_high_life_birth_at_six():
    """В правиле B36/S23 клетка рождается и при шести соседях."""
    game = Life(9, 9, "B36/S23")
    around = [(4, 3), (5, 3), (6, 3), (4, 4), (6, 4), (4, 5)]
    for x, y in around:
        game.set_cell(x, y)
    game.step()
    assert game.is_alive(5, 4)

    usual = Life(9, 9)  # B3/S23: шести соседей мало
    for x, y in around:
        usual.set_cell(x, y)
    usual.step()
    assert not usual.is_alive(5, 4)


@pytest.mark.parametrize("value", [0, 4, 201, 1000, -5])
def test_bad_size(value):
    with pytest.raises(ValueError):
        check_size(value)
    with pytest.raises(ValueError):
        Life(value, 10)


def test_size_not_integer():
    with pytest.raises(ValueError):
        Life("60", 34)
    with pytest.raises(ValueError):
        Life(60.5, 34)


def test_toggle_and_clear():
    game = Life(8, 8)
    assert game.toggle(1, 1) is True
    assert game.is_alive(1, 1)
    assert game.toggle(1, 1) is False
    game.set_cell(2, 2)
    game.clear()
    assert game.population() == 0
    assert game.generation == 0


def test_wrap_edges():
    """Клетки на краю считают соседей с другой стороны поля."""
    game = Life(5, 5)
    game.set_cell(4, 4)
    assert game.neighbours(0, 0) == 1
    game.wrap = False
    assert game.neighbours(0, 0) == 0


def test_resize_keeps_content():
    game = Life(10, 10)
    game.set_cell(1, 1)
    game.resize(20, 6)
    assert (game.width, game.height) == (20, 6)
    assert game.is_alive(1, 1)


def test_randomize_density():
    game = Life(40, 40)
    game.randomize(0.5, rnd=__import__("random").Random(1))
    population = game.population()
    assert 400 < population < 1200


def test_rows_roundtrip():
    game = Life(6, 6)
    game.set_cell(2, 3)
    rows = game.to_rows()
    again = Life.from_rows(rows)
    assert again.to_rows() == rows
    assert (again.width, again.height) == (6, 6)


def test_from_rows_bad_symbol():
    with pytest.raises(ValueError):
        Life.from_rows(["0101", "01x1"])


def test_patterns_have_rectangular_shape():
    for name in names():
        rows = [row for row in cells(name)]
        assert rows, name
        width, height = size(name)
        xs = [x for x, _ in rows]
        ys = [y for _, y in rows]
        assert max(xs) < width and max(ys) < height, name


def test_pattern_place_and_clip():
    game = Life(10, 10)
    placed = place(game, "Блок", 9, 9)
    assert placed == 1  # помещается только одна клетка из четырёх
    assert game.population() == 1


def test_unknown_pattern():
    with pytest.raises(ValueError):
        cells("Дракон")
