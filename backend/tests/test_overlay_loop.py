"""Drive the whole loop with a fake Windows and a fake Tk."""

import os
import sys
import threading
import types
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Box:
    pid, identity = 1, (1,)

    def __init__(self):
        self.value = "Das ist ein Tset."

    def text(self, _limit):
        return self.value

    def bounds(self):
        return 100, 500, 700, 600

    def find(self, _text, offset, length):
        return (offset, length)

    def rectangles(self, span):
        return [(100 + span[0] * 7, 510, span[1] * 7, 16)]


def test_dots_show_at_once_and_result_follows(monkeypatch, tmp_path):
    box, clock = Box(), [100.0]
    win = mock.MagicMock()
    win.dpi_scale.return_value = 1.5
    win.virtual_screen.return_value = (0, 0, 1920, 1080)
    win.process_name.return_value = "notepad.exe"
    win.foreground_process_name.return_value = "notepad.exe"
    win.Desktop.return_value.focused_text_box.return_value = box

    def check(text):
        return [
            {"offset": 12, "length": 4, "message": "Tippfehler", "replacements": ["Test"]}
        ]

    tk = mock.MagicMock()
    tk.Tk.return_value.winfo_pointerxy.return_value = (0, 0)
    monkeypatch.setitem(sys.modules, "lexicon_overlay.win", win)
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    monkeypatch.setattr("PIL.ImageTk.PhotoImage", lambda image: image)
    monkeypatch.delitem(sys.modules, "lexicon_overlay.app", raising=False)
    import lexicon_overlay

    monkeypatch.delattr(lexicon_overlay, "app", raising=False)
    monkeypatch.setattr(lexicon_overlay, "win", win, raising=False)
    from lexicon_overlay import app, client, ui

    monkeypatch.setattr(client, "check_text", check)
    monkeypatch.setenv("APPDATA", str(tmp_path))

    monkeypatch.setattr(app.time, "monotonic", lambda: clock[0])
    overlay = app.Overlay()

    overlay._tick()
    assert overlay.badge_key[0] == "checking"

    clock[0] += 0.3
    overlay._tick()
    for thread in threading.enumerate():
        if thread is not threading.current_thread():
            thread.join(2)
    clock[0] += 1.0
    overlay._tick()
    assert overlay.badge_key[:2] == ("issues", 1)

    overlay.show_card()
    assert {action for _box, action, _index in overlay.hits} >= {"accept", "dismiss", "word"}
    (left, top, *_), *_rest = next(h for h in overlay.hits if h[1] == "dismiss")
    assert ui.hit(overlay.hits, left + 1, top + 1) == ("dismiss", 0)
    overlay.click_card(types.SimpleNamespace(x=left + 1, y=top + 1))
    overlay._tick()
    assert overlay.badge_key[:2] == ("clean", 0)
