"""Главное окно игры «Жизнь»: отрисовка, события, меню и диалоги."""

import random
from pathlib import Path

import pygame

import patterns
import storage
from life import MAX_SIZE, MIN_SIZE, Life, Rule
from theme import (ACCENT, BG, BORDER, DANGER, FIELD, GRID_LINE, MUTED,
                   PANEL, TEXT, WARNING, draw_text, panel)
from ui.dialogs import FileDialog, MessageDialog, SettingsDialog
from ui.widgets import Button, MenuBar, Slider

ROOT = Path(__file__).resolve().parent.parent
SAVE_DIR = ROOT / "saves"

MENU_H = 34
FIELD_TOP = 104
STATUS_H = 34
TOOLBAR_Y = 50
TOOLBAR_H = 36
MIN_WINDOW = (800, 520)
START_WINDOW = (1100, 720)


class App:
    """Приложение целиком: состояние игры и его отображение."""

    def __init__(self):
        pygame.init()
        self.size = self._start_size()
        self.screen = pygame.display.set_mode(self.size, pygame.RESIZABLE)
        pygame.display.set_caption("Жизнь — вариант 25")
        pygame.key.start_text_input()
        self.clock = pygame.time.Clock()

        self.game = Life(60, 34)
        self._demo_field()
        self.speed = 10
        self.playing = False
        self.show_grid = True
        self.dialog = None
        self.accumulator = 0.0
        self.running = True
        self.paint_value = None
        self.mouse_pos = (0, 0)

        self.buttons = self._make_buttons()
        self.speed_slider = Slider((470, 62, 180, 12), self.speed, 1, 30,
                                   self._set_speed)
        self.menu = MenuBar(MENU_H, self._make_menus(), "Жизнь — вариант 25")

    # --- начальная настройка -----------------------------------------------

    @staticmethod
    def _start_size():
        """Размер окна под экран: не больше 1100x720 и не меньше минимального."""
        info = pygame.display.Info()
        width = min(START_WINDOW[0], max(MIN_WINDOW[0], info.current_w - 80))
        height = min(START_WINDOW[1], max(MIN_WINDOW[1], info.current_h - 120))
        return width, height

    def _demo_field(self):
        """Заполняет поле так, чтобы при запуске было на что смотреть."""
        self.game.randomize(0.06, random.Random(5))
        patterns.place(self.game, "Глайдер", 3, 3)
        patterns.place(self.game, "Пульсар", 22, 6)
        patterns.place(self.game, "Лёгкий корабль", 46, 8)
        patterns.place(self.game, "Блинкер", 44, 22)
        patterns.place(self.game, "Блок", 48, 26)

    def _make_buttons(self):
        return {
            "start": Button((16, TOOLBAR_Y, 96, TOOLBAR_H), "Старт",
                            self.toggle_play, kind="primary"),
            "step": Button((120, TOOLBAR_Y, 70, TOOLBAR_H), "Шаг",
                           self.make_step),
            "clear": Button((200, TOOLBAR_Y, 98, TOOLBAR_H), "Очистить",
                            self.clear_field),
            "random": Button((312, TOOLBAR_Y, 120, TOOLBAR_H), "Случайно",
                             self.random_field),
        }

    def _make_menus(self):
        patterns_entries = []
        for name in patterns.names():
            width, height = patterns.size(name)
            patterns_entries.append({
                "label": name,
                "hint": f"{width}×{height}",
                "action": (lambda chosen=name: self.place_pattern(chosen)),
            })
        return [
            {"label": "Файл", "entries": [
                {"label": "Открыть…", "hint": "Ctrl+O",
                 "action": self.dialog_open},
                {"label": "Сохранить…", "hint": "Ctrl+S",
                 "action": self.dialog_save},
                {"separator": True},
                {"label": "Выход", "hint": "Esc", "action": self.quit},
            ]},
            {"label": "Вид", "entries": [
                {"label": "Сетка", "checked": lambda: self.show_grid,
                 "action": self.toggle_grid},
                {"label": "Настройки поля…", "hint": "F2",
                 "action": self.dialog_settings},
                {"separator": True},
                {"label": "Скорость", "hint": f"{self.speed} пок/с",
                 "enabled": False},
            ]},
            {"label": "Шаблоны", "entries": patterns_entries},
            {"label": "Справка", "entries": [
                {"label": "Управление", "hint": "?", "action": self.show_help},
                {"label": "О программе", "action": self.show_about},
            ]},
        ]

    # --- главный цикл ------------------------------------------------------

    def run(self):
        """Работает, пока окно не закроют."""
        while self.running:
            delta = self.clock.tick(60) / 1000.0
            self.mouse_pos = pygame.mouse.get_pos()
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(delta)
            self.draw()
            pygame.display.flip()
        pygame.quit()

    def quit(self):
        """Закрывает приложение."""
        self.running = False

    def update(self, delta):
        """Продвигает игру, если она запущена."""
        if not self.playing or self.dialog is not None:
            return
        interval = 1.0 / max(1, self.speed)
        self.accumulator += delta
        while self.accumulator >= interval:
            self.accumulator -= interval
            self.game.step()

    def handle_event(self, event):
        """Раздаёт событие меню, диалогу или полю."""
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.VIDEORESIZE:
            self.resize(event.size)
            return
        if self.dialog is not None:
            self.dialog.handle(event, self.mouse_pos)
            if self.dialog.closed:
                self.dialog = None
            return
        if self.menu.handle(event):
            return
        for button in self.buttons.values():
            if button.handle(event):
                return
        if self.speed_slider.handle(event):
            return
        if self.handle_field_mouse(event):
            return
        if event.type == pygame.KEYDOWN:
            self.handle_key(event)

    def handle_key(self, event):
        """Горячие клавиши."""
        control = event.mod & pygame.KMOD_CTRL
        if control and event.key == pygame.K_s:
            self.dialog_save()
        elif control and event.key == pygame.K_o:
            self.dialog_open()
        elif event.key == pygame.K_SPACE:
            self.toggle_play()
        elif event.key == pygame.K_RIGHT:
            self.make_step()
        elif event.key == pygame.K_c:
            self.clear_field()
        elif event.key == pygame.K_r:
            self.random_field()
        elif event.key == pygame.K_g:
            self.toggle_grid()
        elif event.key == pygame.K_F2:
            self.dialog_settings()
        elif event.key == pygame.K_ESCAPE:
            self.quit()

    # --- действия ----------------------------------------------------------

    def toggle_play(self):
        """Пуск и пауза."""
        self.playing = not self.playing
        self.accumulator = 0.0
        self.buttons["start"].label = "Пауза" if self.playing else "Старт"

    def make_step(self):
        """Один шаг эволюции."""
        self.game.step()

    def clear_field(self):
        """Очищает поле."""
        self.game.clear()

    def random_field(self):
        """Заполняет поле случайными клетками."""
        self.game.randomize(0.3)

    def toggle_grid(self):
        """Показывает и прячет сетку."""
        self.show_grid = not self.show_grid

    def _set_speed(self, value):
        self.speed = int(round(value))

    def place_pattern(self, name):
        """Ставит фигуру в центр поля."""
        width, height = patterns.size(name)
        x = max(0, (self.game.width - width) // 2)
        y = max(0, (self.game.height - height) // 2)
        patterns.place(self.game, name, x, y)

    # --- мышь по полю ------------------------------------------------------

    def resize(self, size):
        """Подгоняет окно под новый размер."""
        width = max(MIN_WINDOW[0], size[0])
        height = max(MIN_WINDOW[1], size[1])
        self.size = (width, height)
        self.screen = pygame.display.set_mode(self.size, pygame.RESIZABLE)
        if self.dialog is not None and not self.dialog.rect.colliderect(
                self.screen.get_rect()):
            self.dialog.close()
            self.dialog = None

    def field_rect(self):
        """Прямоугольник панели с игровым полем."""
        return pygame.Rect(16, FIELD_TOP, self.size[0] - 32,
                           self.size[1] - FIELD_TOP - STATUS_H)

    def cell_size(self):
        """Размер клетки под текущий размер окна."""
        rect = self.field_rect()
        size = min(rect.width // self.game.width,
                   rect.height // self.game.height)
        return max(2, size)

    def grid_origin(self):
        """Левый верхний угол сетки клеток (поле по центру панели)."""
        rect = self.field_rect()
        cell = self.cell_size()
        offset_x = rect.left + (rect.width - self.game.width * cell) // 2
        offset_y = rect.top + (rect.height - self.game.height * cell) // 2
        return offset_x, offset_y

    def cell_at(self, pos):
        """Клетка под точкой экрана или None."""
        origin_x, origin_y = self.grid_origin()
        cell = self.cell_size()
        column = (pos[0] - origin_x) // cell
        row = (pos[1] - origin_y) // cell
        if 0 <= column < self.game.width and 0 <= row < self.game.height:
            return int(column), int(row)
        return None

    def handle_field_mouse(self, event):
        """Рисует и стирает клетки мышью."""
        if event.type == pygame.MOUSEBUTTONDOWN:
            cell = self.cell_at(event.pos)
            if cell is None:
                return False
            if event.button == 1:
                value = not self.game.is_alive(*cell)
            elif event.button == 3:
                value = False
            else:
                return False
            self.paint_value = value
            self.game.set_cell(cell[0], cell[1], value)
            return True
        if event.type == pygame.MOUSEMOTION and self.paint_value is not None:
            if event.buttons[0] or event.buttons[2]:
                cell = self.cell_at(event.pos)
                if cell is not None:
                    self.game.set_cell(cell[0], cell[1], self.paint_value)
                return True
        if event.type == pygame.MOUSEBUTTONUP:
            self.paint_value = None
        return False

    # --- диалоги -----------------------------------------------------------

    def dialog_settings(self):
        """Открывает настройки поля."""
        self.dialog = SettingsDialog(self.size, self.game.width,
                                     self.game.height, str(self.game.rule),
                                     self.speed, self._apply_settings)

    def _apply_settings(self, width_text, height_text, rule_text, speed):
        """Применяет настройки; возвращает текст ошибки или пустую строку."""
        width_text = width_text.strip()
        height_text = height_text.strip()
        if not width_text.isdigit() or not height_text.isdigit():
            return f"Ширина и высота — целые числа от {MIN_SIZE} до {MAX_SIZE}"
        try:
            rule = Rule(rule_text)
        except ValueError as exc:
            return str(exc)
        try:
            self.game.resize(int(width_text), int(height_text))
        except ValueError as exc:
            return str(exc)
        self.game.rule = rule
        self.speed = int(speed)
        self.speed_slider.set_value(self.speed)
        self.menu = MenuBar(MENU_H, self._make_menus(), "Жизнь — вариант 25")
        return ""

    def dialog_save(self):
        """Открывает окно сохранения."""
        names = storage.list_saves(SAVE_DIR)
        self.dialog = FileDialog(self.size, "Сохранить поле", "Папка saves/",
                                 names, "save", self._do_save)

    def dialog_open(self):
        """Открывает окно выбора сохранения."""
        names = storage.list_saves(SAVE_DIR)
        if not names:
            self.show_message(
                "Нет сохранений",
                "В папке saves/ пока нет файлов .json.\n"
                "Сначала сохраните поле: «Файл → Сохранить…».",
                WARNING)
            return
        self.dialog = FileDialog(self.size, "Открыть поле", "Папка saves/",
                                 names, "open", self._do_open)

    def _do_save(self, name):
        """Сохраняет поле; возвращает текст ошибки или пустую строку."""
        name = name.strip()
        if not name:
            return "Введите имя файла"
        try:
            saved = storage.save(self.game, SAVE_DIR / name)
        except storage.StorageError as exc:
            return str(exc)
        self.show_message("Готово", f"Поле сохранено в «{saved.name}».",
                          ACCENT, "Папка saves/ рядом с программой.")
        return ""

    def _do_open(self, name):
        """Загружает поле; возвращает текст ошибки или пустую строку."""
        try:
            game = storage.load(SAVE_DIR / name)
        except storage.StorageError as exc:
            return str(exc)
        self.game = game
        self.playing = False
        self.buttons["start"].label = "Старт"
        self.menu = MenuBar(MENU_H, self._make_menus(), "Жизнь — вариант 25")
        return ""

    def show_message(self, title, message, color=TEXT, note=""):
        """Показывает простое окно с текстом."""
        self.dialog = MessageDialog(self.size, title, message, color, note)

    def show_help(self):
        """Подсказка по управлению."""
        self.show_message(
            "Управление",
            "Пробел — старт и пауза, → — один шаг.\n"
            "C — очистить поле, R — случайное заполнение, G — сетка.\n"
            "F2 — настройки, Ctrl+S — сохранить, Ctrl+O — открыть.\n"
            "ЛКМ — рисовать клетки, ПКМ — стирать, Esc — выход.",
            TEXT, "Меню «Шаблоны» ставит готовую фигуру в центр поля.")

    def show_about(self):
        """Сведения о программе."""
        self.show_message(
            "О программе",
            "Игра «Жизнь» (Conway's Game of Life).\n"
            "Лабораторная работа № 3, вариант 25.\n\n"
            "Правило B/S, шаблоны фигур, сохранение поля в JSON.\n"
            "Python 3 и pygame.",
            ACCENT)

    # --- отрисовка ---------------------------------------------------------

    def draw(self):
        """Рисует кадр целиком."""
        self.screen.fill(BG)
        self.draw_field(self.screen)
        self.draw_toolbar(self.screen)
        self.draw_status(self.screen)
        self.menu.draw(self.screen, self.mouse_pos)
        if self.dialog is not None:
            scrim = pygame.Surface(self.size)
            scrim.fill((11, 13, 17))
            scrim.set_alpha(175)
            self.screen.blit(scrim, (0, 0))
            self.dialog.draw(self.screen, self.mouse_pos)

    def draw_field(self, surface):
        """Панель поля, сетка и живые клетки."""
        rect = self.field_rect()
        panel(surface, rect, fill=FIELD, border=BORDER, radius=10)
        cell = self.cell_size()
        origin_x, origin_y = self.grid_origin()
        grid_width = self.game.width * cell
        grid_height = self.game.height * cell
        if self.show_grid and cell >= 6:
            for column in range(self.game.width + 1):
                x = origin_x + column * cell
                pygame.draw.line(surface, GRID_LINE, (x, origin_y),
                                 (x, origin_y + grid_height))
            for row in range(self.game.height + 1):
                y = origin_y + row * cell
                pygame.draw.line(surface, GRID_LINE, (origin_x, y),
                                 (origin_x + grid_width, y))
        for row in range(self.game.height):
            for column in range(self.game.width):
                if self.game.is_alive(column, row):
                    pygame.draw.rect(surface, ACCENT,
                                     (origin_x + column * cell,
                                      origin_y + row * cell,
                                      cell - 1, cell - 1))

    def draw_toolbar(self, surface):
        """Кнопки, слайдер скорости и значок правила."""
        for button in self.buttons.values():
            button.draw(surface, self.mouse_pos)
        draw_text(surface, f"Скорость: {self.speed} пок/с", (470, 44),
                  size=12, color=MUTED)
        self.speed_slider.draw(surface)
        chip = pygame.Rect(self.size[0] - 116, TOOLBAR_Y, 100, TOOLBAR_H)
        panel(surface, chip, fill=PANEL, border=ACCENT, radius=8)
        draw_text(surface, str(self.game.rule), chip.center, size=14,
                  color=ACCENT, anchor="center")

    def draw_status(self, surface):
        """Строка состояния внизу окна."""
        top = self.size[1] - STATUS_H
        pygame.draw.line(surface, BORDER, (0, top), (self.size[0], top))
        middle = top + STATUS_H // 2
        draw_text(surface, f"Поколение: {self.game.generation}", (16, middle),
                  size=13, color=MUTED, anchor="midleft")
        draw_text(surface, f"Население: {self.game.population()}", (170, middle),
                  size=13, color=MUTED, anchor="midleft")
        draw_text(surface, f"Правило: {self.game.rule}", (330, middle),
                  size=13, color=MUTED, anchor="midleft")
        draw_text(surface, "ЛКМ — рисовать, ПКМ — стирать",
                  (self.size[0] - 16, middle), size=12, color=(120, 128, 142),
                  anchor="midright")
