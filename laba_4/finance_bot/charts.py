"""Графики: рисуем картинку сами, без внешнего сервера.

Matplotlib работает в фоновом режиме (Agg), фигура собирается
в памяти и уходит в Telegram фотографией. Размер держим
заведомо маленьким: 9×4,8 дюйма при 100 dpi дают PNG около
100 КБ, а лимит фото в Telegram — 10 МБ. Если картинка всё же
не влезет, она перерисуется с меньшим dpi.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from cbr import KeyRate, RatePoint  # noqa: E402

MAX_PHOTO_BYTES = 8 * 1024 * 1024
DPI_STEPS = (100, 80, 60)

COLORS = {
    "key": "#21A038",
    "USD": "#1B2733",
    "EUR": "#3390EC",
}


def chart_png(
    key_rates: list[KeyRate],
    series: dict[str, list[RatePoint]],
    title: str,
) -> bytes:
    """Рисует ставку и курсы валют, возвращает PNG в памяти.

    Ключевая ставка идёт слева ступеньками, курсы — справа
    линиями. Пустые ряды просто пропускаются: если ЦБ не отдал
    один курс, картинка всё равно получится.
    """
    data = b""
    for dpi in DPI_STEPS:
        data = _render(key_rates, series, title, dpi)
        if len(data) <= MAX_PHOTO_BYTES:
            return data
    return data


def _render(
    key_rates: list[KeyRate],
    series: dict[str, list[RatePoint]],
    title: str,
    dpi: int,
) -> bytes:
    """Строит одну фигуру и переводит её в PNG."""
    figure, left = plt.subplots(figsize=(9, 4.8), dpi=dpi)
    right = left.twinx()

    if key_rates:
        left.step(
            [point.day for point in key_rates],
            [point.value for point in key_rates],
            where="post",
            color=COLORS["key"],
            linewidth=2,
            label="Ключевая ставка, %",
        )

    for code, points in series.items():
        if not points:
            continue
        right.plot(
            [point.day for point in points],
            [point.value for point in points],
            color=COLORS.get(code, "#8A94A0"),
            linewidth=1.6,
            label=f"{code}, ₽",
        )

    left.set_title(title, fontsize=12, loc="left", color="#1B2733")
    left.set_ylabel("Ставка, %", color=COLORS["key"])
    right.set_ylabel("Курс, ₽")
    left.grid(True, color="#D8E0E8", linewidth=0.8, alpha=0.8)
    left.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    left.xaxis.set_major_formatter(mdates.DateFormatter("%m.%y"))

    lines = left.get_lines() + right.get_lines()
    labels = [line.get_label() for line in lines]
    left.legend(
        lines,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.13),
        ncol=3,
        frameon=False,
        fontsize=9,
    )

    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    plt.close(figure)
    return buffer.getvalue()
