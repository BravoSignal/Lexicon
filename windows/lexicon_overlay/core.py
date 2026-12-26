"""Decisions of the overlay that need no Windows. Offsets count code points."""

from __future__ import annotations

from dataclasses import dataclass, field

PAUSE_SECONDS = 0.7
TYPING_GRACE_SECONDS = 2.0
MAX_CHARS = 20_000
# Our own windows and places where reading text is unwanted.
ALWAYS_EXCLUDED = ("keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe")


@dataclass(frozen=True)
class Match:
    offset: int
    length: int
    message: str
    replacement: str


def normalize(text: str) -> str:
    """One line break style, so offsets agree between Windows and the checker."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def from_utf16(text: str, units: int) -> int:
    """Turn a UTF-16 offset (LanguageTool) into a code point offset."""
    return len(text.encode("utf-16-le")[: units * 2].decode("utf-16-le", "ignore"))


def to_matches(text: str, raw: list[dict], dictionary: set[str]) -> list[Match]:
    """Keep matches that have a fix and are not in the dictionary."""
    matches = []
    for item in raw:
        start = from_utf16(text, item["offset"])
        end = from_utf16(text, item["offset"] + item["length"])
        replacements = item.get("replacements") or []
        word = text[start:end]
        if not replacements or end <= start or word.strip().lower() in dictionary:
            continue
        if "\n" in word:
            continue
        matches.append(Match(start, end - start, item.get("message", ""), replacements[0]))
    return sorted(matches, key=lambda m: m.offset)


def is_excluded(process_name: str, user_excluded: list[str]) -> bool:
    name = process_name.lower()
    return name in ALWAYS_EXCLUDED or name in {n.lower() for n in user_excluded}


def edit_end(before: str, after: str) -> int:
    """Offset just behind the last changed character."""
    limit = min(len(before), len(after))
    start = 0
    while start < limit and before[start] == after[start]:
        start += 1
    tail = 0
    while tail < limit - start and before[-1 - tail] == after[-1 - tail]:
        tail += 1
    return len(after) - tail


def apply_order(matches: list[Match]) -> list[Match]:
    """Back to front, without overlaps, so earlier offsets stay valid."""
    ordered, boundary = [], None
    for match in sorted(matches, key=lambda m: m.offset, reverse=True):
        if boundary is None or match.offset + match.length <= boundary:
            ordered.append(match)
            boundary = match.offset
    return ordered


@dataclass
class TextState:
    """Follows the text of the focused box."""

    text: str = ""
    changed_at: float = 0.0
    typed_end: int = -1
    checked: str | None = None
    matches: list[Match] = field(default_factory=list)

    def update(self, text: str, now: float) -> bool:
        if text == self.text:
            return False
        self.typed_end = edit_end(self.text, text) if self.text else -1
        self.text, self.changed_at, self.matches = text, now, []
        return True

    def needs_check(self, now: float) -> bool:
        return (
            bool(self.text.strip())
            and len(self.text) <= MAX_CHARS
            and self.checked != self.text
            and now - self.changed_at >= PAUSE_SECONDS
        )

    def set_result(self, text: str, matches: list[Match]) -> None:
        self.checked = text
        if text == self.text:
            self.matches = matches

    def visible(self, now: float) -> list[Match]:
        """All matches except the word that is being typed."""
        if self.checked != self.text:
            return []
        if now - self.changed_at >= TYPING_GRACE_SECONDS:
            return self.matches
        end = self.typed_end
        typing = end > 0 and self.text[end - 1] not in " \n.,;:!?)"
        return [
            m for m in self.matches
            if not (typing and m.offset < end <= m.offset + m.length)
        ]
