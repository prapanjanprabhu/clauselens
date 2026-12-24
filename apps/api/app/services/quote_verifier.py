"""Deterministic quote verification. No model output is trusted here.

A quote is verified only if its canonical form is an exact, whole-word substring
of the document's canonical text. There is deliberately no fuzzy matching.
"""

from dataclasses import dataclass

from .normalization import DocumentIndex, normalize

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
    start = index.text.find(needle)
    while start != -1 and len(found) < MAX_OCCURRENCES:
        end = start + len(needle)
        if not _splits_token(index.text, start, end):
            found.append(_to_occurrence(index, texts, start, end))
        start = index.text.find(needle, start + 1)
    if not found:
        return Verification(False, "not_found", [])
    return Verification(True, None, found)
