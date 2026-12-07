"""Лабораторная работа № 3. Вариант 25: игра «Жизнь».

Модель игры: поле, правило рождения/выживания, один шаг эволюции.
Здесь нет pygame, поэтому модель можно проверять тестами отдельно от окна.
"""

DEFAULT_RULE = "B3/S23"

# Размеры поля, которые разрешает интерфейс
MIN_SIZE = 5
MAX_SIZE = 200


class RuleError(ValueError):
    """Правило записано не так, как надо."""


class Rule:
    """Правило игры вроде «B3/S23».

    B — при скольких живых соседях мёртвая клетка рождается,
    S — при скольких живых соседях живая клетка выживает.
    """

    def __init__(self, text=DEFAULT_RULE):
        if not isinstance(text, str):
            raise RuleError("Правило должно быть строкой, например B3/S23")
        parts = text.strip().upper().split("/")
        if len(parts) != 2:
            raise RuleError(f"Правило «{text}» должно иметь вид B3/S23")
        born_text, survive_text = parts
        if not born_text.startswith("B") or not survive_text.startswith("S"):
            raise RuleError(f"Правило «{text}» должно иметь вид B3/S23")
        self.born = self._parse(born_text[1:], text)
        self.survive = self._parse(survive_text[1:], text)

    @staticmethod
    def _parse(digits, text):
        numbers = set()
        for symbol in digits:
            if symbol not in "012345678":
                raise RuleError(f"В правиле «{text}» лишний символ «{symbol}»")
            numbers.add(int(symbol))
        if not numbers:
            raise RuleError(f"В правиле «{text}» не указано ни одного числа")
        return frozenset(numbers)

    def __str__(self):
        born = "".join(str(n) for n in sorted(self.born))
        survive = "".join(str(n) for n in sorted(self.survive))
        return f"B{born}/S{survive}"

    def __eq__(self, other):
        return str(self) == str(other)

    def __repr__(self):
        return f"Rule('{self}')"


def check_size(value, name="размер"):
    """Проверяет размер поля и возвращает его же."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name.capitalize()} поля должен быть целым числом")
    if not MIN_SIZE <= value <= MAX_SIZE:
        raise ValueError(f"{name.capitalize()} поля должен быть от {MIN_SIZE} "
                         f"до {MAX_SIZE}, а не {value}")
    return value


class Life:
    """Поле игры «Жизнь» и один шаг эволюции."""

    def __init__(self, width=60, height=34, rule=DEFAULT_RULE, wrap=True):
        self.width = check_size(width, "ширина")
        self.height = check_size(height, "высота")
        self.rule = rule if isinstance(rule, Rule) else Rule(rule)
        # за границей поля клетки заворачиваются на другую сторону
        self.wrap = wrap
        self.generation = 0
        self._grid = [[0] * self.width for _ in range(self.height)]

    # --- доступ к клеткам ---

    def is_alive(self, x, y):
        return self._grid[y][x] == 1

    def set_cell(self, x, y, alive=True):
        self._grid[y][x] = 1 if alive else 0

    def toggle(self, x, y):
        """Переключает клетку и возвращает её новое состояние."""
        self._grid[y][x] = 0 if self._grid[y][x] else 1
        return self._grid[y][x] == 1

    def in_field(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    # --- наполнение поля ---

    def clear(self):
        self._grid = [[0] * self.width for _ in range(self.height)]
        self.generation = 0

    def randomize(self, density=0.3, rnd=None):
        """Заполняет поле случайными клетками."""
        if not 0.0 <= density <= 1.0:
            raise ValueError("Плотность должна быть от 0.0 до 1.0")
        import random

        rnd = rnd or random.Random()
        self._grid = [[1 if rnd.random() < density else 0
                       for _ in range(self.width)] for _ in range(self.height)]
        self.generation = 0

    def population(self):
        return sum(sum(row) for row in self._grid)

    # --- эволюция ---

    def neighbours(self, x, y):
        """Считает живых соседей вокруг клетки."""
        count = 0
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = x + dx, y + dy
                if self.wrap:
                    nx %= self.width
                    ny %= self.height
                elif not self.in_field(nx, ny):
                    continue
                count += self._grid[ny][nx]
        return count

    def step(self):
        """Один шаг эволюции. Возвращает число живых клеток."""
        new_grid = [[0] * self.width for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                alive = self._grid[y][x] == 1
                count = self.neighbours(x, y)
                if alive:
                    new_grid[y][x] = 1 if count in self.rule.survive else 0
                else:
                    new_grid[y][x] = 1 if count in self.rule.born else 0
        self._grid = new_grid
        self.generation += 1
        return self.population()

    # --- размеры ---

    def resize(self, width, height):
        """Меняет размер поля, сохраняя то, что помещается."""
        width = check_size(width, "ширина")
        height = check_size(height, "высота")
        new_grid = [[0] * width for _ in range(height)]
        for y in range(min(height, self.height)):
            for x in range(min(width, self.width)):
                new_grid[y][x] = self._grid[y][x]
        self.width, self.height = width, height
        self._grid = new_grid

    # --- сохранение в виде строк ---

    def to_rows(self):
        """Поле в виде строк из нулей и единиц."""
        return ["".join(str(cell) for cell in row) for row in self._grid]

    @classmethod
    def from_rows(cls, rows, rule=DEFAULT_RULE, generation=0, wrap=True):
        """Собирает поле из строк «0101...»."""
        if not rows:
            raise ValueError("Пустое поле")
        height = len(rows)
        width = len(rows[0])
        life = cls(width, height, rule, wrap)
        for y, row in enumerate(rows):
            if len(row) != width:
                raise ValueError(f"Строка {y} короче остальных")
            for x, symbol in enumerate(row):
                if symbol not in "01":
                    raise ValueError(f"В клетке ({x}, {y}) символ «{symbol}»")
                life._grid[y][x] = int(symbol)
        life.generation = generation
        return life

    def __repr__(self):
        return (f"Life({self.width}x{self.height}, {self.rule}, "
                f"поколение {self.generation})")
