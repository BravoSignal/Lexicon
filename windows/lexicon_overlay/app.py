"""The overlay: red lines, a badge and a card above other programs."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

from PIL import ImageTk

from . import core, ui, win

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
import languagetool  # noqa: E402

CLEAR = "#ff00ff"  # drawn as fully transparent
RED = "#e5484d"
POLL_MS = 80
SETTINGS = Path(os.environ.get("APPDATA", ".")) / "Lexicon" / "overlay.json"


def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS.read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    return {
        "excluded": list(data.get("excluded", [])),
        "dictionary": list(data.get("dictionary", [])),
    }


class Overlay:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.desktop = win.Desktop()
        self.settings = load_settings()
        self.state = core.TextState()
        self.box = None
        self.spans = []  # (match, range) of the lines on screen
        self.undo = None  # (text after, [(offset, old, new)])
        self.checking = False
        self.result = None
        self.drawn = None
        self.hotkey = threading.Event()

        self.lines = self._window(click_through=True)
        self.lines.attributes("-transparentcolor", CLEAR)
        self.origin_x, self.origin_y, width, height = win.virtual_screen()
        self.lines.geometry(f"{width}x{height}+{self.origin_x}+{self.origin_y}")
        self.canvas = tk.Canvas(self.lines, bg=CLEAR, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.scale = win.dpi_scale()
        self.dismissed = set()
        self.card_open = False
        self.card_entered = False
        self.card_left_at = None
        self.hits = []
        self.badge_key = None

        self.badge = self._window()
        self.badge_label = tk.Label(self.badge, borderwidth=0, cursor="hand2")
        self.badge_label.pack()
        self.badge_label.bind("<Enter>", lambda _e: self.card_open or self.show_card())
        self.badge_label.bind("<Button-1>", lambda _e: self.show_card())
        self.card = self._window()
        self.card_label = tk.Label(self.card, borderwidth=0)
        self.card_label.pack()
        self.card_label.bind("<Button-1>", self.click_card)
        self.card_label.bind("<Motion>", self.hover_card)

    def _window(self, click_through: bool = False) -> tk.Toplevel:
        window = tk.Toplevel(self.root)
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.click_through = click_through
        # Tk takes the focus on every deiconify(). So Tk maps the window once,
        # off screen, and Windows hides and shows it from then on.
        window.geometry("+-32000+-32000")
        window.update()
        win.style_window(window.winfo_id(), click_through)
        window.withdraw = lambda: win.show_window(window.winfo_id(), False)
        window.withdraw()
        return window

    def _show(self, window):
        window.update_idletasks()
        # Tk can reset the styles, so set them each time.
        win.style_window(window.winfo_id(), window.click_through)
        win.show_window(window.winfo_id(), True)
        if not window.click_through:
            win.round_corners(window.winfo_id())

    # --- loop -------------------------------------------------------------

    def tick(self):
        try:
            self._tick()
        except Exception as exc:  # a program can vanish while we read it
            print(f"skipped: {type(exc).__name__}", file=sys.stderr)
            self.hide()
        self.root.after(POLL_MS, self.tick)

    def _tick(self):
        if self.hotkey.is_set():
            self.hotkey.clear()
            self.correct_selection()
        box = self.desktop.focused_text_box()
        if box and box.pid == os.getpid():
            return  # the pointer is on our own card
        if box and core.is_excluded(win.process_name(box.pid), self.settings["excluded"]):
            box = None
        if not box:
            self.box = None
            self.hide()
            return
        if not self.box or self.box.identity != box.identity:
            self.state, self.undo = core.TextState(), None
            self.close_card()
        self.box = box
        now = time.monotonic()
        fresh = self.result
        if fresh:
            self.state.set_result(*fresh)
            self.result = None
        if self.state.update(box.text(core.MAX_CHARS), now):
            self.close_card()
        if self.state.needs_check(now) and not self.checking:
            self.checking = True
            lines = self.state.missing()
            threading.Thread(target=self._check, args=(lines,), daemon=True).start()
        self.draw(self.visible(now), now)
        if fresh and self.card_open:
            self.show_card()
        self.auto_close(now)

    def visible(self, now: float):
        text = self.state.text
        return [
            m for m in self.state.visible(now)
            if (text[m.offset : m.offset + m.length], m.message) not in self.dismissed
        ]

    def _check(self, lines: list[str]):
        text = "\n".join(lines)
        try:
            words = {w.lower() for w in self.settings["dictionary"]}
            raw = languagetool.check_text(text, "de-DE")
            self.result = (lines, core.to_matches(text, raw, words))
        except Exception as exc:
            print(f"check failed: {exc}", file=sys.stderr)
            time.sleep(2)  # do not hammer a checker that is down
        finally:
            self.checking = False

    # --- drawing ----------------------------------------------------------

    def hide(self):
        self.drawn = self.badge_key = None
        self.spans = []
        self.close_card()
        for window in (self.lines, self.badge):
            window.withdraw()

    def draw(self, matches, now: float):
        left, top, right, bottom = self.box.bounds()
        self.spans, lines = [], []
        for match in matches:
            span = self.box.find(self.state.text, match.offset, match.length)
            if span is None:
                continue
            self.spans.append((match, span))
            for x, y, w, h in self.box.rectangles(span):
                if top <= y + h <= bottom + 2:
                    left_end = x - self.origin_x
                    lines.append((left_end, y + h - self.origin_y, left_end + w))
        self.draw_badge(len(matches), now, right, bottom)
        if tuple(lines) == self.drawn:
            return
        self.drawn = tuple(lines)
        self.canvas.delete("all")
        step = 3 * self.scale
        for x1, y, x2 in lines:
            points, x, up = [], x1, False
            while x <= x2:
                points += [x, y - (step if up else 0)]
                x, up = x + step, not up
            if len(points) >= 4:
                self.canvas.create_line(*points, fill=RED, width=max(1, round(self.scale)))
        self._show(self.lines)

    def draw_badge(self, count: int, now: float, right: int, bottom: int):
        """The dots show from the first keystroke until the result is there."""
        if not self.state.text.strip():
            self.badge_key = None
            self.badge.withdraw()
            return
        mode = "checking" if self.state.pending else "issues" if count else "clean"
        frame = int(now * 4) % 3 if mode == "checking" else 0
        # Bottom right, left of the place where send buttons usually sit.
        x = right - round(96 * self.scale)
        y = bottom - round((ui.BADGE + 4) * self.scale)
        key = (mode, count, frame, x, y)
        if key == self.badge_key:
            return
        shown = self.badge_key is not None
        self.badge_key = key
        self.badge_image = ImageTk.PhotoImage(ui.badge(mode, count, frame, self.scale))
        self.badge_label.config(image=self.badge_image)
        self.badge.geometry(f"+{x}+{y}")
        if not shown:
            self._show(self.badge)

    def show_card(self):
        if not self.box:
            return
        text = self.state.text
        rows = [
            ui.Row(text[m.offset : m.offset + m.length], m.replacement, m.message)
            for m, _span in self.spans
        ]
        can_undo = bool(self.undo and self.undo[0] == text)
        picture, self.hits = ui.card(
            rows, can_undo, win.process_name(self.box.pid), self.scale
        )
        self.card_image = ImageTk.PhotoImage(picture)
        self.card_label.config(image=self.card_image)
        _left, top, right, _bottom = self.box.bounds()
        x = max(0, right - picture.width)
        y = max(0, top - picture.height - 6)
        self.card.geometry(f"{picture.width}x{picture.height}+{x}+{y}")
        if not self.card_open:
            self.card_entered, self.card_left_at = False, None
        self.card_open = True
        self._show(self.card)

    def close_card(self):
        self.card_open = False
        self.card.withdraw()

    def auto_close(self, now: float):
        """Close the card after the pointer has left it."""
        if not self.card_open:
            return
        x, y = self.root.winfo_pointerxy()
        inside = any(
            w.winfo_rootx() <= x <= w.winfo_rootx() + w.winfo_width()
            and w.winfo_rooty() <= y <= w.winfo_rooty() + w.winfo_height()
            for w in (self.card, self.badge)
        )
        if inside:
            self.card_entered |= self.card.winfo_rooty() <= y <= (
                self.card.winfo_rooty() + self.card.winfo_height()
            )
            self.card_left_at = None
            return
        self.card_left_at = self.card_left_at or now
        # More time on the way from the badge up to the card.
        if now - self.card_left_at > (0.6 if self.card_entered else 3.0):
            self.close_card()

    def hover_card(self, event):
        self.card_label.config(cursor="hand2" if ui.hit(self.hits, event.x, event.y) else "")

    def click_card(self, event):
        found = ui.hit(self.hits, event.x, event.y)
        if not found:
            return
        action, index = found
        if action == "close":
            self.close_card()
        elif action == "all":
            self.accept_all()
        elif action == "undo":
            self.undo_last()
        elif action == "exclude":
            self.exclude(win.process_name(self.box.pid))
        elif index < len(self.spans):
            match = self.spans[index][0]
            word = self.state.text[match.offset : match.offset + match.length]
            if action == "accept":
                self.accept([match])
            elif action == "word":
                self.add_word(word)
            else:
                self.dismissed.add((word, match.message))
                self.close_card()

    # --- changes ----------------------------------------------------------

    def _replace(self, offset: int, old: str, new: str) -> bool:
        """Select one span, type the fix and confirm the result."""
        text = self.box.text(core.MAX_CHARS)
        if text[offset : offset + len(old)] != old:
            return False
        span = self.box.find(text, offset, len(old))
        if span is None:
            return False
        span.Select()
        win.type_text(new)
        expected = text[:offset] + new + text[offset + len(old) :]
        for _ in range(20):  # programs apply typed input a moment later
            time.sleep(0.02)
            if self.box.text(core.MAX_CHARS) == expected:
                return True
        return False

    def accept(self, matches):
        if not self.box:
            return
        self.close_card()
        steps = []
        for match in core.apply_order(matches):
            old = self.state.text[match.offset : match.offset + match.length]
            if not self._replace(match.offset, old, match.replacement):
                break
            steps.append((match.offset, old, match.replacement))
        self.undo = (self.box.text(core.MAX_CHARS), steps) if steps else None

    def accept_all(self):
        self.accept([match for match, _span in self.spans])

    def undo_last(self):
        self.close_card()
        if not self.box or not self.undo or self.box.text(core.MAX_CHARS) != self.undo[0]:
            return
        for offset, old, new in reversed(self.undo[1]):
            if not self._replace(offset, new, old):
                break
        self.undo = None

    def correct_selection(self):
        """Hotkey for programs that give text but no positions."""
        # The last box first: releasing Alt may already have moved the focus.
        box = self.box or self.desktop.focused_text_box()
        if not box or core.is_excluded(win.process_name(box.pid), self.settings["excluded"]):
            return
        text = box.selection()
        if not text.strip() or len(text) > core.MAX_CHARS or "\n" in text:
            return
        fixed = text
        for match in core.apply_order(core.to_matches(text, languagetool.check_text(text, "de-DE"), set())):
            fixed = fixed[: match.offset] + match.replacement + fixed[match.offset + match.length :]
        while not win.hotkey_released():
            time.sleep(0.02)
        if fixed == text:
            return
        # Releasing Alt opens the menu bar in some programs (Notepad).
        time.sleep(0.1)
        box.element.SetFocus()
        time.sleep(0.1)
        focused = self.desktop.focused_text_box()
        if focused and focused.identity == box.identity and box.selection() == text:
            win.type_text(fixed)

    def add_word(self, word: str):
        self.settings["dictionary"].append(word)
        self.save()

    def exclude(self, name: str):
        self.settings["excluded"].append(name)
        self.save()

    def save(self):
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(self.settings, ensure_ascii=False, indent=1), "utf-8")
        self.state.recheck()
        self.close_card()


def main():
    win.make_dpi_aware()
    overlay = Overlay()
    win.listen_hotkey(overlay.hotkey)
    # A first check loads the German rules, which takes several seconds.
    threading.Thread(
        target=languagetool.check_text,
        args=("Das ist ein Tset.", "de-DE"),
        daemon=True,
    ).start()
    print("Lexicon overlay is running. Close this window to stop it.")
    overlay.tick()
    try:
        overlay.root.mainloop()
    finally:
        languagetool.close_tool()


if __name__ == "__main__":
    main()
