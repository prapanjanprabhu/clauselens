"""Deterministic quote verification. No model output is trusted here.

A quote is verified only if its characters appear in the document exactly, in
order, without cutting a word or number. Spacing is ignored, because text
extraction adds and removes spaces, except where it would change a number.
There is deliberately no fuzzy matching.
"""

import re
from dataclasses import dataclass

from .normalization import OPTIONAL_HYPHEN, DocumentIndex, normalize

MIN_QUOTE_CHARS = 8
MAX_OCCURRENCES = 50


@dataclass(frozen=True)
class Segment:
    block: int
    start: int  # offsets into the block's original text, end exclusive
    end: int


@dataclass(frozen=True)
class Occurrence:
    segments: list[Segment]
    text: str  # the document's own characters, not the model's


@dataclass(frozen=True)
class Verification:
    verified: bool
    reason: str | None
    occurrences: list[Occurrence]


def _splits_token(text: str, start: int, end: int) -> bool:
    """True if the match cuts a word or number, e.g. "100,000" in "1,100,000"."""

    def joined(left: int, right: int) -> bool:
        if left < 0 or right >= len(text):
            return False
        a, b = text[left], text[right]
        if a.isalnum() and b.isalnum():
            return True
        # digit separator: "1,|100" or "2.|5"
        if a in ",." and b.isdigit() and left > 0 and text[left - 1].isdigit():
            return True
        return b in ",." and a.isdigit() and right + 1 < len(text) and text[right + 1].isdigit()

    return joined(start - 1, start) or joined(end - 1, end)


# A number together with the spaces and separators inside it.
_NUMBER = re.compile(r"\d(?:\d|[,. ](?=[ \d]))*")


def _pattern(needle: str) -> re.Pattern:
    """The quote without spaces, allowing a line-end hyphen to be there or not."""
    chars = [f"[-{OPTIONAL_HYPHEN}]" if c == "-" else re.escape(c) for c in needle if c != " "]
    return re.compile(f"{OPTIONAL_HYPHEN}?".join(chars))


def _to_occurrence(index: DocumentIndex, texts: list[str], start: int, end: int) -> Occurrence:
    spans: dict[int, list[int]] = {}
    for pos in index.positions[start:end]:
        if pos is None:
            continue
        span = spans.setdefault(pos.block, [pos.offset, pos.offset + 1])
        span[1] = max(span[1], pos.offset + 1)
    segments = []
    for block, (first, last) in spans.items():
        # keep combining accents with their base letter
        while last < len(texts[block]) and normalize(texts[block][first:last]) == normalize(
            texts[block][first : last + 1]
        ) and not texts[block][last].isspace():
            last += 1
        segments.append(Segment(block, first, last))
    text = "\n".join(texts[s.block][s.start : s.end] for s in segments)
    return Occurrence(segments, text)


def verify_quote(quote: str, texts: list[str], index: DocumentIndex | None = None) -> Verification:
    """Find every exact occurrence of `quote` in one document's blocks."""
    needle = normalize(quote)
    if len(needle) < MIN_QUOTE_CHARS:
        return Verification(False, "quote_too_short", [])
    index = index or DocumentIndex(texts)
    found: list[Occurrence] = []
    pattern, numbers = _pattern(needle), _NUMBER.findall(needle)
    match = pattern.search(index.compact)
    while match and len(found) < MAX_OCCURRENCES:
        start = index.compact_offsets[match.start()]
        end = index.compact_offsets[match.end() - 1] + 1
        # "1 100" and "1100" are different numbers, whatever extraction did
        if not _splits_token(index.text, start, end) and _NUMBER.findall(index.text[start:end]) == numbers:
            found.append(_to_occurrence(index, texts, start, end))
        match = pattern.search(index.compact, match.start() + 1)
    if not found:
        return Verification(False, "not_found", [])
    return Verification(True, None, found)
