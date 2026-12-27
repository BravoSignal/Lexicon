"""Decisions of the overlay that need no Windows. Offsets count code points."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

PAUSE_SECONDS = 0.25
TYPING_GRACE_SECONDS = 1.0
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


def lines_of(text: str) -> list[tuple[int, str]]:
    """Each line with its offset."""
    found, offset = [], 0
    for line in text.split("\n"):
        found.append((offset, line))
        offset += len(line) + 1
    return found


def carry_over(matches: list[Match], before: str, after: str) -> list[Match]:
    """Keep the marks an edit did not touch, so they do not flicker."""
    end = edit_end(before, after)
    delta = len(after) - len(before)
    start = 0
    while start < min(len(before), len(after)) and before[start] == after[start]:
        start += 1
    kept = []
    for match in matches:
        if match.offset + match.length < start:
            kept.append(match)
        elif match.offset >= end - delta:
            kept.append(replace(match, offset=match.offset + delta))
    return kept


@dataclass
class TextState:
    """Follows the text of the focused box.

    Results are cached per line, so only changed lines are checked again.
    """

    text: str = ""
    changed_at: float = 0.0
    typed_end: int = -1
    cache: dict[str, list[Match]] = field(default_factory=dict)
    matches: list[Match] = field(default_factory=list)

    def update(self, text: str, now: float) -> bool:
        if text == self.text:
            return False
        before, self.text = self.text, text
        self.typed_end = edit_end(before, text) if before else -1
        self.changed_at = now
        self.matches = carry_over(self.matches, before, text)
        if not self.missing():
            self._compose()
        return True

    def missing(self) -> list[str]:
        """Lines without a result."""
        if len(self.text) > MAX_CHARS:
            return []
        return list(
            dict.fromkeys(
                line for _, line in lines_of(self.text)
                if line.strip() and line not in self.cache
            )
        )

    @property
    def pending(self) -> bool:
        return bool(self.missing())

    def needs_check(self, now: float) -> bool:
        return self.pending and now - self.changed_at >= PAUSE_SECONDS

    def set_result(self, lines: list[str], matches: list[Match]) -> None:
        """Take the matches of the lines, joined with line breaks."""
        for offset, line in lines_of("\n".join(lines)):
            self.cache[line] = [
                replace(m, offset=m.offset - offset)
                for m in matches
                if offset <= m.offset < offset + len(line)
            ]
        if not self.missing():
            self._compose()

    def recheck(self) -> None:
        self.cache.clear()
        self.matches = []

    def _compose(self) -> None:
        self.matches = [
            replace(m, offset=m.offset + offset)
            for offset, line in lines_of(self.text)
            for m in self.cache.get(line, [])
        ]

    def visible(self, now: float) -> list[Match]:
        """All matches except the word that is being typed."""
        if now - self.changed_at >= TYPING_GRACE_SECONDS:
            return self.matches
        end = self.typed_end
        word_end = ("", " ", "\n", ".", ",", ";", ":", "!", "?", ")")
        typing = end > 0 and self.text[end - 1 : end] not in word_end
        return [
            m for m in self.matches
            if not (typing and m.offset < end <= m.offset + m.length)
        ]
