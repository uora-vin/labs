"""Цвета, шрифты и мелкие помощники рисования (тёмная тема)."""

import pygame

# --- палитра ---------------------------------------------------------------

BG = (20, 22, 27)          # фон окна
FIELD = (16, 18, 23)       # фон игрового поля
PANEL = (30, 34, 43)       # панели и диалоги
PANEL2 = (37, 42, 53)      # кнопки, шапки диалогов
BORDER = (44, 50, 64)      # рамки
TEXT = (232, 234, 240)     # основной текст
MUTED = (152, 161, 178)    # подписи, подсказки
ACCENT = (99, 230, 168)    # мятный акцент: живые клетки, главная кнопка
ACCENT_TEXT = (13, 34, 25)  # текст на акцентном фоне
WARNING = (242, 180, 65)
DANGER = (242, 112, 109)
GRID_LINE = (28, 31, 39)
SCRIM = (11, 13, 17)       # затемнение под диалогом
INPUT_BG = (22, 25, 32)

FONT_NAME = "segoeui"

_fonts = {}


def font(size, bold=False):
    """Шрифт нужного размера (с поддержкой кириллицы)."""
    if not pygame.font.get_init():
        pygame.font.init()
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = pygame.font.SysFont(FONT_NAME, size, bold=bold)
    return _fonts[key]


def text_size(text, size=15, bold=False):
    """Ширина и высота текста в пикселях (w — ширина, h — высота)."""
    width, height = font(size, bold).size(text)
    return pygame.Vector2(width, height)


def draw_text(surface, text, pos, size=15, color=TEXT, bold=False,
              anchor="topleft"):
    """Рисует текст и возвращает его прямоугольник."""
    image = font(size, bold).render(text, True, color)
    rect = image.get_rect()
    setattr(rect, anchor, pos)
    surface.blit(image, rect)
    return rect


def panel(surface, rect, fill=None, border=None, radius=8, width=1):
    """Прямоугольник с закруглёнными углами и, если нужно, рамкой."""
    rect = pygame.Rect(rect)
    if fill is not None:
        pygame.draw.rect(surface, fill, rect, border_radius=radius)
    if border is not None:
        pygame.draw.rect(surface, border, rect, width=width,
                         border_radius=radius)


def lighten(color, amount=12):
    """Делает цвет светлее (для наведения мыши)."""
    return tuple(min(255, value + amount) for value in color)


def wrap_text(text, width, size=13):
    """Разбивает текст на строки по ширине."""
    lines = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        line = ""
        for word in paragraph.split():
            test = (line + " " + word).strip()
            if line and text_size(test, size).x > width:
                lines.append(line)
                line = word
            else:
                line = test
        lines.append(line)
    return lines
