"""The overlay: red lines, a badge and a card above other programs."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

from . import core, win

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
import languagetool  # noqa: E402

CLEAR = "#ff00ff"  # drawn as fully transparent
RED, GREEN, GREY, DARK = "#9f2f2d", "#346538", "#5f5e5b", "#111111"
POLL_MS = 150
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

        self.badge = self._window()
        self.badge_label = tk.Label(self.badge, fg="white", font=("Segoe UI", 9, "bold"), width=3)
        self.badge_label.pack()
        self.badge_label.bind("<Enter>", lambda _e: self.show_card())
        self.badge_label.bind("<Button-1>", lambda _e: self.show_card())
        self.card = self._window()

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
            self.card.withdraw()
        self.box = box
        now = time.monotonic()
        if self.result:
            self.state.set_result(*self.result)
            self.result = None
        if self.state.update(box.text(core.MAX_CHARS), now):
            self.card.withdraw()
        if self.state.needs_check(now) and not self.checking:
            self.checking = True
            threading.Thread(target=self._check, args=(self.state.text,), daemon=True).start()
        self.draw(self.state.visible(now))

    def _check(self, text: str):
        try:
            words = {w.lower() for w in self.settings["dictionary"]}
            raw = languagetool.check_text(text, "de-DE")
            self.result = (text, core.to_matches(text, raw, words))
        except Exception as exc:
            print(f"check failed: {exc}", file=sys.stderr)
            self.result = (text, [])
        finally:
            self.checking = False

    # --- drawing ----------------------------------------------------------

    def hide(self):
        self.drawn = None
        self.spans = []
        for window in (self.lines, self.badge, self.card):
            window.withdraw()

    def draw(self, matches):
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
        pending = self.state.checked != self.state.text
        picture = (tuple(lines), len(matches), pending, left, top, right, bottom)
        if picture == self.drawn:
            return
        self.drawn = picture
        self.canvas.delete("all")
        for x1, y, x2 in lines:
            points, x, up = [], x1, False
            while x <= x2:
                points += [x, y - (3 if up else 0)]
                x, up = x + 3, not up
            if len(points) >= 4:
                self.canvas.create_line(*points, fill=RED, width=1)
        self._show(self.lines)
        if not self.state.text.strip():
            self.badge.withdraw()
            return
        if pending:
            self.badge_label.config(text="…", bg=GREY)
        elif matches:
            self.badge_label.config(text=str(len(matches)), bg=RED)
        else:
            self.badge_label.config(text="✓", bg=GREEN)
        # Bottom right, left of the place where send buttons usually sit.
        self.badge.geometry(f"+{right - 90}+{bottom - 28}")
        self._show(self.badge)

    def show_card(self):
        for child in self.card.winfo_children():
            child.destroy()
        frame = tk.Frame(self.card, bg="white", highlightbackground=GREY, highlightthickness=1)
        frame.pack()
        head = tk.Frame(frame, bg="white")
        head.pack(fill="x", padx=8, pady=6)
        if len(self.spans) > 1:
            self._button(head, "Alle annehmen", self.accept_all, DARK)
        if self.undo and self.undo[0] == self.state.text:
            self._button(head, "Rückgängig", self.undo_last)
        self._button(head, "×", self.card.withdraw)
        for match, _span in self.spans[:8]:
            row = tk.Frame(frame, bg="white")
            row.pack(fill="x", padx=8, pady=2)
            word = self.state.text[match.offset : match.offset + match.length]
            tk.Label(row, text=f"{word}  →  {match.replacement}", bg="white").pack(side="left")
            self._button(row, "Annehmen", lambda m=match: self.accept([m]), side="right")
            self._button(row, "Ins Wörterbuch", lambda w=word: self.add_word(w), side="right")
        if not self.spans and not self.undo:
            tk.Label(frame, text="Keine Fehler gefunden.", bg="white").pack(padx=8, pady=6)
        name = win.process_name(self.box.pid) if self.box else ""
        if name:
            self._button(frame, f"In {name} ausschalten", lambda: self.exclude(name))
        self.card.update_idletasks()
        _left, top, right, _bottom = self.box.bounds()
        x = max(0, right - self.card.winfo_reqwidth())
        y = max(0, top - self.card.winfo_reqheight() - 6)
        self.card.geometry(f"+{x}+{y}")
        self._show(self.card)

    def _button(self, parent, label, command, color=None, side="left"):
        options = {"bg": color, "fg": "white"} if color else {}
        tk.Button(parent, text=label, command=command, relief="groove", **options).pack(
            side=side, padx=2, pady=2
        )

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
        self.card.withdraw()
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
        self.card.withdraw()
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
        self.state.checked = None
        self.card.withdraw()


def main():
    win.make_dpi_aware()
    overlay = Overlay()
    win.listen_hotkey(overlay.hotkey)
    languagetool.warm_up("de-DE")
    print("Lexicon overlay is running. Close this window to stop it.")
    overlay.tick()
    try:
        overlay.root.mainloop()
    finally:
        languagetool.close_tool()


if __name__ == "__main__":
    main()
