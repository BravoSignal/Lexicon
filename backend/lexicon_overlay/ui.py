"""Pictures of the badge and the card, in the look of the browser extension.

Tk draws jagged corners, so everything is painted with Pillow at three times
the size and scaled down. Nothing here needs Windows.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SS = 3  # supersampling
WHITE, INK, MUTED, LINE = "#ffffff", "#111111", "#5f5e5b", "#eaeaea"
BORDER, GOLD, SOFT = "#d8d7d3", "#dbb961", "#f7f6f3"
RED, GREEN = "#9f2f2d", "#346538"
CARD_WIDTH = 360
MAX_ROWS = 4
ICON = Path(__file__).with_name("icon.png")


@lru_cache(maxsize=32)
def font(size: int, bold: bool = False):
    names = (
        ("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")
    )
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


class Painter:
    """Draws in logical pixels."""

    def __init__(self, width: int, height: int, scale: float):
        self.k = scale * SS
        self.size = (round(width * scale), round(height * scale))
        self.image = Image.new("RGB", (self.size[0] * SS, self.size[1] * SS), WHITE)
        self.draw = ImageDraw.Draw(self.image)

    def _box(self, box):
        return [round(value * self.k) for value in box]

    def rect(self, box, radius=6, fill=None, outline=None, width=1):
        self.draw.rounded_rectangle(
            self._box(box), round(radius * self.k), fill, outline, max(1, round(width * self.k))
        )

    def dot(self, x, y, radius, fill):
        self.draw.ellipse(self._box((x - radius, y - radius, x + radius, y + radius)), fill)

    def line(self, points, fill, width=1.0):
        self.draw.line(self._box(points), fill, max(1, round(width * self.k)), joint="curve")

    def text(self, x, y, value, size=13, fill=INK, bold=False, anchor="lm"):
        self.draw.text(
            (x * self.k, y * self.k), value, fill, font(round(size * self.k), bold), anchor
        )

    def width(self, value, size=13, bold=False) -> float:
        return font(round(size * self.k), bold).getlength(value) / self.k

    def fit(self, value, space, size=13, bold=False) -> str:
        if self.width(value, size, bold) <= space:
            return value
        while value and self.width(value + "…", size, bold) > space:
            value = value[:-1]
        return value + "…"

    def result(self) -> Image.Image:
        return self.image.resize(self.size, Image.LANCZOS)


BADGE = 34


def badge(mode: str, count: int = 0, frame: int = 0, scale: float = 1.0) -> Image.Image:
    """mode is "checking", "issues" or "clean"."""
    p = Painter(BADGE, BADGE, scale)
    p.rect((0.5, 0.5, BADGE - 0.5, BADGE - 0.5), 8, WHITE, BORDER)
    if ICON.exists():
        with Image.open(ICON) as source:
            size = round(20 * p.k)
            icon = source.convert("RGBA").resize((size, size), Image.LANCZOS)
        p.image.paste(icon, (round(4 * p.k), round(4 * p.k)), icon)
    if mode == "checking":
        p.rect((9, 22, 33, 33), 5.5, WHITE, BORDER)
        for i in range(3):
            active = i == frame % 3
            p.dot(14.5 + 6.5 * i, 27.5 - (1.5 if active else 0), 2.2, INK if active else "#b9b7b0")
    elif mode == "issues":
        label = str(count) if count < 100 else "99"
        left = 33 - max(15, p.width(label, 10, True) + 8)
        p.rect((left, 18, 33, 33), 7.5, RED)
        p.text((left + 33) / 2, 25.5, label, 10, WHITE, True, "mm")
    else:
        p.dot(25.5, 25.5, 7.5, GREEN)
        p.line((22, 25.5, 24.5, 28, 29, 23), WHITE, 1.8)
    return p.result()


@dataclass(frozen=True)
class Row:
    word: str
    replacement: str
    message: str


def card(rows: list[Row], can_undo: bool, program: str, scale: float = 1.0):
    """Return the picture and the clickable areas as (box, action, index)."""
    shown = rows[:MAX_ROWS]
    bulk = len(rows) > 1 or can_undo
    height = 44 + (40 if bulk else 0) + 108 * len(shown) + (0 if rows else 40)
    height += (22 if len(rows) > MAX_ROWS else 0) + 34
    p = Painter(CARD_WIDTH, height, scale)
    hits = []

    def button(x, y, label, action, index=0, style="outline", width=None):
        width = width or p.width(label, 12, True) + 22
        box = (x, y, x + width, y + 26)
        if style == "dark":
            p.rect(box, 6, INK)
        elif style == "outline":
            p.rect(box, 6, WHITE, BORDER)
        ink = WHITE if style == "dark" else (MUTED if style == "plain" else INK)
        p.text(x + width / 2, y + 13, label, 12, ink, True, "mm")
        hits.append((tuple(v * scale for v in box), action, index))
        return x + width + 6

    p.text(14, 22, "Lexicon", 14, INK, True)
    button(CARD_WIDTH - 36, 9, "×", "close", style="plain", width=26)
    p.line((0, 43, CARD_WIDTH, 43), LINE)
    y = 44
    if bulk:
        x = 10
        if len(rows) > 1:
            x = button(x, y + 9, "Alle annehmen", "all", style="dark")
        if can_undo:
            button(x, y + 9, "Rückgängig", "undo")
        y += 40
    if not rows:
        p.text(14, y + 22, "Alles gut. Ich habe keine Fehler gefunden.", 13, MUTED)
        y += 40
    for index, row in enumerate(shown):
        top = y + 6
        p.rect((8, top, CARD_WIDTH - 8, top + 100), 8, WHITE, GOLD)
        p.text(18, top + 16, p.fit(row.message, CARD_WIDTH - 36, 12), 12, MUTED)
        p.rect((18, top + 30, CARD_WIDTH - 18, top + 58), 6, SOFT)
        word = p.fit(row.word, 125, 13)
        p.text(27, top + 44, word, 13, RED)
        end = 27 + p.width(word, 13)
        p.line((27, top + 45, end, top + 45), RED)
        p.text(end + 8, top + 44, "→", 13, MUTED)
        p.text(end + 28, top + 44, p.fit(row.replacement, CARD_WIDTH - end - 56, 13, True), 13,
               GREEN, True)
        x = button(18, top + 66, "Annehmen", "accept", index, "dark")
        x = button(x, top + 66, "Verwerfen", "dismiss", index)
        button(x, top + 66, "Ins Wörterbuch", "word", index)
        y += 108
    if len(rows) > MAX_ROWS:
        p.text(14, y + 13, f"und {len(rows) - MAX_ROWS} weitere", 12, MUTED)
        y += 22
    if program:
        button(8, y + 4, p.fit(f"In {program} ausschalten", 300, 12, True), "exclude",
               style="plain")
    return p.result(), hits


def hit(hits, x: float, y: float):
    for (left, top, right, bottom), action, index in hits:
        if left <= x <= right and top <= y <= bottom:
            return action, index
    return None
