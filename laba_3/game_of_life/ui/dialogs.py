"""Модальные окна: настройки поля, выбор файла и сообщения."""

import pygame

from theme import (ACCENT, ACCENT_TEXT, BORDER, DANGER, INPUT_BG, MUTED,
                   PANEL, PANEL2, TEXT, draw_text, panel, text_size,
                   wrap_text)
from ui.widgets import Button, InputField, Slider


class Dialog:
    """Основа модального окна: шапка, тело, кнопки снизу."""

    HEADER = 46

    def __init__(self, title, width, height, screen_size):
        self.title = title
        self.title_color = TEXT
        self.closed = False
        self.error = ""
        width = min(width, max(320, screen_size[0] - 40))
        height = min(height, max(220, screen_size[1] - 40))
        self.rect = pygame.Rect(0, 0, width, height)
        self.rect.center = (screen_size[0] // 2, screen_size[1] // 2)
        self.fields = []
        self.buttons = []
        self.ok_action = None

    # --- события -----------------------------------------------------------

    def handle(self, event, mouse_pos):
        """Обрабатывает событие; возвращает True, если оно поглощено."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.ok_action is not None:
                    self.ok_action()
                    return True
        for field in self.fields:
            if field.handle(event):
                return True
        for button in self.buttons:
            if button.handle(event):
                return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if not self.rect.collidepoint(event.pos):
                return True
        return False

    def close(self):
        """Закрывает окно без применения изменений."""
        self.closed = True

    # --- отрисовка ---------------------------------------------------------

    def draw(self, surface, mouse_pos):
        """Рисует окно целиком."""
        panel(surface, self.rect, fill=PANEL, border=BORDER, radius=14)
        header = pygame.Rect(self.rect.left, self.rect.top, self.rect.width,
                             self.HEADER)
        pygame.draw.rect(surface, PANEL2, header, border_radius=14)
        pygame.draw.rect(surface, PANEL2, header.move(0, 23))
        draw_text(surface, self.title,
                  (header.left + 20, header.centery), size=16,
                  color=self.title_color, bold=True, anchor="midleft")
        self.draw_body(surface, mouse_pos)
        for field in self.fields:
            field.draw(surface)
        for button in self.buttons:
            button.draw(surface, mouse_pos)
        if self.error:
            draw_text(surface, self.error,
                      (self.rect.left + 20, self.rect.bottom - 80), size=12,
                      color=DANGER)

    def draw_body(self, surface, mouse_pos):
        """Тело окна — переопределяется наследниками."""


class SettingsDialog(Dialog):
    """Настройки: размер поля, правило и скорость."""

    def __init__(self, screen_size, width, height, rule, speed, on_apply):
        super().__init__("Настройки", 520, 400, screen_size)
        self.on_apply = on_apply
        left = self.rect.left + 20
        inner = self.rect.width - 40
        field_width = (inner - 20) // 2
        self.width_field = InputField((left, self.rect.top + 88, field_width, 38),
                                      str(width), limit=3)
        self.height_field = InputField((left + field_width + 20,
                                        self.rect.top + 88, field_width, 38),
                                       str(height), limit=3)
        self.rule_field = InputField((left, self.rect.top + 170, field_width, 38),
                                     rule, limit=10)
        self.speed_slider = Slider((left, self.rect.top + 278, inner - 20, 12),
                                   speed, 1, 30)
        self.fields = [self.width_field, self.height_field, self.rule_field]
        self.buttons = [
            Button((left, self.rect.bottom - 58, 160, 38), "По умолчанию",
                   self._reset, size=13),
            Button((self.rect.right - 260, self.rect.bottom - 58, 110, 38),
                   "Отмена", self.close, size=14),
            Button((self.rect.right - 140, self.rect.bottom - 58, 120, 38),
                   "Сохранить", self._confirm, kind="primary", size=14),
        ]
        self.ok_action = self._confirm

    def _reset(self):
        self.width_field.text = "60"
        self.height_field.text = "34"
        self.rule_field.text = "B3/S23"
        self.speed_slider.set_value(10)

    def _confirm(self):
        message = self.on_apply(self.width_field.text, self.height_field.text,
                                self.rule_field.text, int(self.speed_slider.value))
        if message:
            self.error = message
        else:
            self.closed = True

    def draw_body(self, surface, mouse_pos):
        left = self.rect.left + 20
        top = self.rect.top
        inner = self.rect.width - 40
        field_width = (inner - 20) // 2
        draw_text(surface, "Ширина поля", (left, top + 64), size=12,
                  color=MUTED)
        draw_text(surface, "Высота поля", (left + field_width + 20, top + 64),
                  size=12, color=MUTED)
        draw_text(surface, "Правило", (left, top + 146), size=12, color=MUTED)
        draw_text(surface, "B — клетки для рождения, S — для выживания",
                  (left, top + 218), size=12, color=MUTED)
        draw_text(surface, f"Скорость: {int(self.speed_slider.value)} пок/с",
                  (left, top + 252), size=12, color=MUTED)
        self.speed_slider.draw(surface)


class FileDialog(Dialog):
    """Сохранение и открытие поля: список файлов плюс поле имени."""

    ROWS = 3

    def __init__(self, screen_size, title, folder_text, names, mode,
                 on_confirm):
        super().__init__(title, 560, 430, screen_size)
        self.mode = mode
        self.names = list(names)
        self.on_confirm = on_confirm
        self.folder_text = folder_text
        self.offset = 0
        self.selected = self.names[0] if self.names else ""
        left = self.rect.left + 20
        inner = self.rect.width - 40
        self.row_rects = [pygame.Rect(left, self.rect.top + 86 + 44 * index,
                                      inner, 40)
                          for index in range(self.ROWS)]
        self.name_field = None
        if mode == "save":
            self.name_field = InputField((left, self.rect.top + 262, inner, 38),
                                         self.selected, limit=40)
            self.fields.append(self.name_field)
        self.buttons = [
            Button((self.rect.right - 260, self.rect.bottom - 58, 110, 38),
                   "Отмена", self.close, size=14),
            Button((self.rect.right - 140, self.rect.bottom - 58, 120, 38),
                   "Сохранить" if mode == "save" else "Открыть",
                   self._confirm, kind="primary", size=14),
        ]
        self.ok_action = self._confirm

    def _choose(self, name):
        self.selected = name
        self.error = ""
        if self.name_field is not None:
            self.name_field.text = name

    def _confirm(self):
        if self.mode == "save":
            name = self.name_field.text.strip() if self.name_field else ""
        else:
            name = self.selected
        if not name:
            self.error = "Выберите файл из списка"
            return
        message = self.on_confirm(name)
        if message:
            self.error = message
        else:
            self.closed = True

    def handle(self, event, mouse_pos):
        if event.type == pygame.MOUSEWHEEL:
            limit = max(0, len(self.names) - self.ROWS)
            self.offset = max(0, min(limit, self.offset - event.y))
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, rect in enumerate(self.row_rects):
                position = self.offset + index
                if position >= len(self.names):
                    continue
                if rect.collidepoint(event.pos):
                    self._choose(self.names[position])
                    return True
        return super().handle(event, mouse_pos)

    def draw_body(self, surface, mouse_pos):
        left = self.rect.left + 20
        top = self.rect.top
        name = self.folder_text
        if len(self.names) > self.ROWS:
            name += f"  (всего {len(self.names)})"
        if not self.names:
            name += "   —   сохранений пока нет"
        draw_text(surface, name, (left, top + 62), size=12, color=MUTED)
        for index, rect in enumerate(self.row_rects):
            position = self.offset + index
            file_name = self.names[position] if position < len(self.names) else ""
            chosen = bool(file_name) and file_name == self.selected
            panel(surface, rect, fill=PANEL2 if chosen else INPUT_BG,
                  border=BORDER if file_name else (34, 38, 46), radius=8)
            if chosen:
                pygame.draw.rect(surface, ACCENT,
                                 (rect.left + 1, rect.top + 8, 3,
                                  rect.height - 16), border_radius=2)
            if file_name:
                draw_text(surface, file_name, (rect.left + 16, rect.centery),
                          size=14, color=TEXT if chosen else MUTED,
                          anchor="midleft")
            elif index == 0:
                draw_text(surface, "Пусто", (rect.left + 16, rect.centery),
                          size=13, color=(96, 104, 118), anchor="midleft")
        if self.mode == "save":
            draw_text(surface, "Имя файла", (left, top + 240), size=12,
                      color=MUTED)
            draw_text(surface, "Расширение .json добавится само",
                      (left, top + 316), size=12, color=MUTED)
        else:
            draw_text(surface, "Выберите файл в списке и нажмите «Открыть»",
                      (left, top + 262), size=12, color=MUTED)


class MessageDialog(Dialog):
    """Простое окно с текстом: ошибка, подсказка, «готово»."""

    def __init__(self, screen_size, title, message, color=TEXT, note=""):
        lines = wrap_text(message, 400, 13)
        height = max(240, 96 + len(lines) * 20 + 70)
        super().__init__(title, 500, height, screen_size)
        self.lines = lines
        self.note = note
        self.title_color = color
        self.icon_color = color
        self.buttons = [
            Button((self.rect.right - 140, self.rect.bottom - 58, 120, 38),
                   "Понятно", self.close, kind="primary", size=14),
        ]
        self.ok_action = self.close

    def draw_body(self, surface, mouse_pos):
        left = self.rect.left + 20
        top = self.rect.top + 70
        icon = pygame.Rect(left, top, 44, 44)
        panel(surface, icon, fill=INPUT_BG, border=self.icon_color, radius=10)
        draw_text(surface, "!", icon.center, size=22, color=self.icon_color,
                  bold=True, anchor="center")
        y = top
        for line in self.lines:
            draw_text(surface, line, (left + 64, y), size=13, color=TEXT)
            y += 20
        if self.note:
            y += 8
            for line in wrap_text(self.note, 400, 12):
                draw_text(surface, line, (left + 64, y), size=12, color=MUTED)
                y += 18
