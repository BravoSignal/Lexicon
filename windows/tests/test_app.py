"""Accept and undo against a fake text box, without Windows."""

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class FakeSpan:
    def __init__(self, box, offset, length):
        self.box, self.offset, self.length = box, offset, length

    def Select(self):
        self.box.selected = (self.offset, self.length)


class FakeBox:
    def __init__(self, text):
        self.value, self.selected = text, (0, 0)

    def text(self, _limit):
        return self.value

    def find(self, _text, offset, length):
        return FakeSpan(self, offset, length)


def test_accept_all_and_undo(monkeypatch):
    box = FakeBox("Das ist gu und Feler")

    def type_text(new):
        start, length = box.selected
        box.value = box.value[:start] + new + box.value[start + length :]

    fake = types.ModuleType("lexicon_overlay.win")
    fake.type_text = type_text
    monkeypatch.setitem(sys.modules, "lexicon_overlay.win", fake)
    monkeypatch.setitem(sys.modules, "tkinter", types.ModuleType("tkinter"))
    monkeypatch.setitem(sys.modules, "languagetool", types.ModuleType("languagetool"))
    from lexicon_overlay import app, core

    overlay = app.Overlay.__new__(app.Overlay)
    overlay.box = box
    overlay.card = types.SimpleNamespace(withdraw=lambda: None)
    overlay.state = core.TextState(text=box.value)
    overlay.undo = None
    matches = [core.Match(8, 2, "", "gut"), core.Match(15, 5, "", "Fehler")]

    overlay.accept(matches)
    assert box.value == "Das ist gut und Fehler"

    overlay.state = core.TextState(text=box.value)
    overlay.undo_last()
    assert box.value == "Das ist gu und Feler"
