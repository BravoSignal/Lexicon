import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lexicon_overlay import core


def raw(offset, length, fix="x"):
    return {"offset": offset, "length": length, "message": "m", "replacements": [fix]}


def test_utf16_offsets_survive_emoji():
    text = "😀 Feler"
    (match,) = core.to_matches(text, [raw(3, 5, "Fehler")], set())
    assert text[match.offset : match.offset + match.length] == "Feler"


def test_dictionary_words_and_line_breaks_are_skipped():
    assert core.to_matches("Ab\ncd Bennt", [raw(1, 3), raw(6, 5)], {"bennt"}) == []


def test_word_being_typed_stays_unmarked_until_the_pause():
    state = core.TextState()
    state.update("Das ist ", 0.0)
    state.update("Das ist gu", 1.0)
    state.set_result(["Das ist gu"], [core.Match(8, 2, "m", "gut")])
    assert state.visible(1.5) == []
    assert len(state.visible(2.1)) == 1


def test_old_results_are_not_drawn_on_new_text():
    state = core.TextState()
    state.update("Feler", 0.0)
    assert state.needs_check(1.0)
    state.update("Fehler", 1.1)
    state.set_result(["Feler"], [core.Match(0, 5, "m", "Fehler")])
    assert state.visible(5.0) == []
    assert state.pending


def test_only_changed_lines_are_checked_and_marks_stay():
    state = core.TextState()
    state.update("Ein Feler\nzwei", 0.0)
    state.set_result(state.missing(), [core.Match(4, 5, "m", "Fehler")])
    assert not state.pending
    state.update("Ein Feler\nzwei drei", 1.0)
    assert state.missing() == ["zwei drei"]
    assert [m.offset for m in state.visible(1.0)] == [4]


def test_marks_move_with_text_typed_before_them():
    before = "Feler"
    moved = core.carry_over([core.Match(0, 5, "m", "Fehler")], before, "Ja Feler")
    assert [m.offset for m in moved] == [3]


def test_apply_order_is_back_to_front_without_overlaps():
    matches = [core.Match(0, 3, "", "a"), core.Match(2, 3, "", "b"), core.Match(8, 2, "", "c")]
    assert [m.offset for m in core.apply_order(matches)] == [8, 2]


def test_password_managers_are_excluded():
    assert core.is_excluded("KeePass.exe", [])
    assert core.is_excluded("Discord.exe", ["discord.exe"])
    assert not core.is_excluded("notepad.exe", [])
