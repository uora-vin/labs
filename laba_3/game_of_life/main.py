"""Запуск игры «Жизнь». Лабораторная работа № 3, вариант 25.

Запуск: python main.py
"""

import sys
import traceback


def main():
    """Запускает приложение и возвращает код выхода."""
    try:
        import pygame  # noqa: F401  (проверяем, что библиотека установлена)
    except ImportError:
        print("Не установлен pygame. Установите его командой:\n"
              "    pip install pygame-ce")
        return 1

    from ui.app import App

    app = None
    try:
        app = App()
        app.run()
    except Exception as error:  # окно не должно закрываться молча
        traceback.print_exc()
        show_error(app, error)
        return 1
    return 0


def show_error(app, error):
    """Показывает сообщение об ошибке поверх окна, если это возможно."""
    import pygame

    from theme import DANGER
    from ui.dialogs import MessageDialog

    if not pygame.display.get_init() or pygame.display.get_surface() is None:
        print(f"Ошибка: {error}")
        return
    try:
        screen = pygame.display.get_surface()
        size = screen.get_size()
        dialog = MessageDialog(
            size, "Ошибка", f"Что-то пошло не так: {error}", DANGER,
            "Подробности — в консоли, из которой запущена программа.")
        scrim = pygame.Surface(size)
        scrim.fill((11, 13, 17))
        scrim.set_alpha(150)
        clock = pygame.time.Clock()
        while not dialog.closed:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    dialog.closed = True
                    break
                dialog.handle(event, pygame.mouse.get_pos())
            screen.fill((20, 22, 27))
            screen.blit(scrim, (0, 0))
            dialog.draw(screen, pygame.mouse.get_pos())
            pygame.display.flip()
            clock.tick(30)
        pygame.quit()
    except Exception:  # если и это не получилось — хотя бы текст в консоль
        print(f"Ошибка: {error}")


if __name__ == "__main__":
    sys.exit(main())
