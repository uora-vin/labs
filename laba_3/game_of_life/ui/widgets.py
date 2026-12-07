"""Простые виджеты: кнопка, слайдер, поле ввода и строка меню."""

import pygame

from theme import (ACCENT, ACCENT_TEXT, BORDER, DANGER, INPUT_BG, MUTED,
                   PANEL, PANEL2, TEXT, draw_text, lighten, panel, text_size)


class Button:
    """Кнопка с подписью; по клику вызывает действие."""

    STYLES = {
        "normal": (PANEL2, BORDER, TEXT, False),
        "primary": (ACCENT, None, ACCENT_TEXT, True),
        "ghost": (None, None, MUTED, False),
        "danger": (None, DANGER, DANGER, False),
    }

    def __init__(self, rect, label, action=None, kind="normal", size=15):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.action = action
        self.kind = kind
        self.size = size
        self.enabled = True
        self.visible = True

    def draw(self, surface, mouse_pos):
        """Рисует кнопку, подсвечивая её под мышью."""
        if not self.visible:
            return
        fill, border, color, bold = self.STYLES[self.kind]
        if not self.enabled:
            fill = PANEL if fill else None
            color = (110, 118, 132)
        elif fill is not None and self.rect.collidepoint(mouse_pos):
            fill = lighten(fill, 10)
        panel(surface, self.rect, fill=fill, border=border, radius=8)
        draw_text(surface, self.label, self.rect.center, size=self.size,
                  color=color, bold=bold, anchor="center")

    def handle(self, event):
        """Возвращает True, если событие обработано."""
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                if self.action is not None:
                    self.action()
                return True
        return False


class Slider:
    """Горизонтальный слайдер с плавающим значением."""

    KNOB = 8

    def __init__(self, rect, value=0.5, minimum=0.0, maximum=1.0,
                 on_change=None):
        self.rect = pygame.Rect(rect)
        self.minimum = minimum
        self.maximum = maximum
        self.value = value
        self.on_change = on_change
        self.dragging = False

    def set_value(self, value):
        """Ставит значение без вызова обработчика."""
        self.value = max(self.minimum, min(self.maximum, value))

    def _update_from_x(self, x):
        left = self.rect.left + self.KNOB
        right = self.rect.right - self.KNOB
        ratio = (x - left) / max(1, right - left)
        ratio = max(0.0, min(1.0, ratio))
        new_value = self.minimum + ratio * (self.maximum - self.minimum)
        if new_value != self.value:
            self.value = new_value
            if self.on_change is not None:
                self.on_change(new_value)

    def handle(self, event):
        """Тянет ползунок мышью."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.inflate(0, 20).collidepoint(event.pos):
                self.dragging = True
                self._update_from_x(event.pos[0])
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging:
                self.dragging = False
                return True
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self._update_from_x(event.pos[0])
            return True
        return False

    def draw(self, surface):
        """Рисует дорожку и ползунок."""
        track = pygame.Rect(self.rect.left, self.rect.centery - 2,
                            self.rect.width, 4)
        pygame.draw.rect(surface, PANEL2, track, border_radius=2)
        left = self.rect.left + self.KNOB
        right = self.rect.right - self.KNOB
        span = self.maximum - self.minimum
        ratio = (self.value - self.minimum) / span if span else 0.0
        knob_x = int(left + ratio * (right - left))
        filled = pygame.Rect(track.left, track.top, knob_x - track.left, 4)
        pygame.draw.rect(surface, ACCENT, filled, border_radius=2)
        pygame.draw.circle(surface, ACCENT, (knob_x, self.rect.centery),
                           self.KNOB)


class InputField:
    """Поле ввода одной строки с мигающим курсором."""

    def __init__(self, rect, text="", limit=16, on_change=None):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.limit = limit
        self.on_change = on_change
        self.focused = False

    def _changed(self):
        if self.on_change is not None:
            self.on_change(self.text)

    def handle(self, event):
        """Ввод с клавиатуры, когда поле в фокусе."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.rect.collidepoint(event.pos)
            return self.focused
        if not self.focused:
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
                self._changed()
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER,
                             pygame.K_TAB, pygame.K_ESCAPE):
                return False
            return False
        if event.type == pygame.TEXTINPUT:
            if len(self.text) < self.limit:
                self.text += event.text
                self._changed()
            return True
        return False

    def draw(self, surface):
        """Рисует рамку, текст и курсор."""
        border = ACCENT if self.focused else BORDER
        panel(surface, self.rect, fill=INPUT_BG, border=border, radius=8)
        text_rect = draw_text(surface, self.text,
                              (self.rect.left + 12, self.rect.centery),
                              size=14, anchor="midleft")
        if self.focused and (pygame.time.get_ticks() // 500) % 2 == 0:
            caret_x = min(text_rect.right + 2, self.rect.right - 10)
            pygame.draw.line(surface, ACCENT, (caret_x, self.rect.top + 10),
                             (caret_x, self.rect.bottom - 10), 1)


class MenuBar:
    """Верхняя строка меню с выпадающими списками.

    items — список словарей вида
        {"label": "Файл", "entries": [...]}
    запись списка — либо {"separator": True}, либо
        {"label": "Открыть…", "hint": "Ctrl+O", "action": функция,
         "checked": функция или None, "enabled": True}
    """

    HEIGHT_ITEM = 34
    HEIGHT_SEPARATOR = 9

    def __init__(self, height, items, right_text=""):
        self.height = height
        self.items = items
        self.right_text = right_text
        self.width = 0
        self.open_index = None
        self._headers = []

    # --- геометрия ---------------------------------------------------------

    def layout(self, width):
        """Пересчитывает положение пунктов меню под ширину окна."""
        self.width = width
        self._headers = []
        x = 8
        for index, item in enumerate(self.items):
            item_width = text_size(item["label"], 15).x + 28
            self._headers.append((pygame.Rect(x, 0, item_width, self.height),
                                  index))
            x += item_width

    @staticmethod
    def _entry_height(entry):
        if entry.get("separator"):
            return MenuBar.HEIGHT_SEPARATOR
        return MenuBar.HEIGHT_ITEM

    def _dropdown(self):
        """Прямоугольник списка и прямоугольники его строк."""
        if self.open_index is None or not self._headers:
            return None, []
        header_rect = self._headers[self.open_index][0]
        entries = self.items[self.open_index]["entries"]
        width = 180
        for entry in entries:
            if entry.get("separator"):
                continue
            width = max(width, text_size(entry["label"], 14).x
                        + text_size(entry.get("hint", ""), 12).x + 86)
        height = sum(self._entry_height(e) for e in entries) + 12
        rect = pygame.Rect(header_rect.left, self.height, width, height)
        if rect.right > self.width - 8:
            rect.right = self.width - 8
        rows = []
        y = rect.top + 6
        for entry in entries:
            row_height = self._entry_height(entry)
            rows.append((entry, pygame.Rect(rect.left + 6, y,
                                            rect.width - 12, row_height)))
            y += row_height
        return rect, rows

    # --- отрисовка ---------------------------------------------------------

    def draw(self, surface, mouse_pos):
        """Рисует строку меню и открытый список, если он есть."""
        self.layout(surface.get_width())
        bar = pygame.Rect(0, 0, self.width, self.height)
        pygame.draw.rect(surface, (17, 19, 24), bar)
        pygame.draw.line(surface, BORDER, (0, self.height - 1),
                         (self.width, self.height - 1))
        for rect, index in self._headers:
            pointing = rect.collidepoint(mouse_pos) and self.open_index is None
            active = self.open_index == index or pointing
            if active:
                panel(surface, rect.inflate(-8, -10).move(4, 5),
                      fill=PANEL, radius=6)
            draw_text(surface, self.items[index]["label"], rect.center,
                      size=15, color=TEXT if active else MUTED,
                      anchor="center")
        if self.right_text:
            draw_text(surface, self.right_text,
                      (self.width - 16, self.height // 2), size=12,
                      color=(120, 128, 142), anchor="midright")
        if self.open_index is not None:
            self._draw_dropdown(surface, mouse_pos)

    def _draw_dropdown(self, surface, mouse_pos):
        rect, rows = self._dropdown()
        if rect is None:
            return
        panel(surface, rect, fill=PANEL, border=BORDER, radius=10)
        for entry, row in rows:
            if entry.get("separator"):
                middle = row.centery
                pygame.draw.line(surface, BORDER, (row.left + 6, middle),
                                 (row.right - 6, middle))
                continue
            enabled = entry.get("enabled", True)
            hovered = row.collidepoint(mouse_pos) and enabled
            if hovered:
                panel(surface, row, fill=PANEL2, radius=6)
            color = TEXT if enabled else (110, 118, 132)
            checked = entry.get("checked")
            if checked is not None and checked():
                pygame.draw.circle(surface, ACCENT,
                                   (row.left + 12, row.centery), 3)
            draw_text(surface, entry["label"],
                      (row.left + 26, row.centery), size=14, color=color,
                      anchor="midleft")
            hint = entry.get("hint", "")
            if hint:
                draw_text(surface, hint, (row.right - 10, row.centery),
                          size=12, color=(120, 128, 142), anchor="midright")

    # --- события -----------------------------------------------------------

    def handle(self, event):
        """Клик по заголовку открывает меню, клик по пункту — выполняет."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, index in self._headers:
                if rect.collidepoint(event.pos):
                    self.open_index = None if self.open_index == index else index
                    return True
            if self.open_index is not None:
                _, rows = self._dropdown()
                for entry, row in rows:
                    if entry.get("separator") or not row.collidepoint(event.pos):
                        continue
                    self.open_index = None
                    if entry.get("enabled", True) and entry.get("action"):
                        entry["action"]()
                    return True
                self.open_index = None
                return True
            return False
        if event.type == pygame.MOUSEMOTION and self.open_index is not None:
            for rect, index in self._headers:
                if rect.collidepoint(event.pos):
                    self.open_index = index
                    break
        return False
