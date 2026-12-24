"""Canonical text used for quote verification.

Every canonical character remembers where it came from (block index and offset),
so a match can always be turned back into the original text and its position.
"""

import unicodedata
from dataclasses import dataclass

# Typographic variants that never change the wording of a clause.
_PUNCT = str.maketrans(
    {
        "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u2032": "'",
        "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2033": '"',
        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
        "\u2014": "-", "\u2212": "-",
    }
)
# Invisible characters that PDF and Word producers insert inside words.
_INVISIBLE = {"\u00ad", "\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"}


OPTIONAL_HYPHEN = "\x00"


@dataclass(frozen=True)
class SourcePos:
    block: int  # index into the block list the text was built from
    offset: int  # character offset inside that block's text


def _clusters(text: str):
    """Yield (start, cluster) so that accents stay with their base letter."""
    start = 0
    for i in range(1, len(text) + 1):
        if i == len(text) or not unicodedata.combining(text[i]):
            yield start, text[start:i]
            start = i


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Return canonical text and, for each canonical char, its source offset.

    Whitespace runs collapse to one space; leading and trailing space is dropped.
    """
    out: list[str] = []
    offsets: list[int] = []
    pending_space: int | None = None
    for start, cluster in _clusters(text):
        for ch in unicodedata.normalize("NFKC", cluster).translate(_PUNCT):
            if ch in _INVISIBLE:
                continue
            if ch.isspace():
                if out and pending_space is None:
                    pending_space = start
                continue
            if pending_space is not None:
                out.append(" ")
                offsets.append(pending_space)
                pending_space = None
            out.append(ch)
            offsets.append(start)
    return "".join(out), offsets


def normalize(text: str) -> str:
    return normalize_with_map(text)[0]


class DocumentIndex:
    """One canonical string for a whole document, so quotes can cross pages."""

    def __init__(self, texts: list[str], skip: set[int] | None = None):
        skip = skip or set()
        parts: list[str] = []
        self.positions: list[SourcePos | None] = []
        wrapped: list[int] = []  # hyphens that end a line
        length = 0
        previous = ""
        for block, text in enumerate(texts):
            if block in skip:
                continue
            canonical, offsets = normalize_with_map(text)
            if not canonical:
                continue
            # A line ending in "word-" continues on the next line with no space.
            hyphenated = len(previous) > 1 and previous[-1] == "-" and previous[-2].isalnum()
            if parts and not hyphenated:
                parts.append(" ")
                self.positions.append(None)  # separator has no source character
                length += 1
            elif hyphenated:
                wrapped.append(length - 1)
            length += len(canonical)
            parts.append(canonical)
            self.positions.extend(SourcePos(block, o) for o in offsets)
            previous = canonical
        self.text = "".join(parts)
        self.compact, self.compact_offsets = self._without_spaces(set(wrapped))

    def _without_spaces(self, wrapped: set[int]) -> tuple[str, list[int]]:
        """The text with no spaces, for matching across extraction spacing errors.

        A hyphen that splits a word over a line break becomes OPTIONAL_HYPHEN.
        """
        text, out, offsets = self.text, [], []
        for i, ch in enumerate(text):
            if ch == " ":
                continue
            if ch == "-" and i > 0 and text[i - 1].isalpha():
                after = i + 1 if i in wrapped else i + 2 if text[i + 1 : i + 2] == " " else None
                if after is not None and text[after : after + 1].isalpha():
                    ch = OPTIONAL_HYPHEN
            out.append(ch)
            offsets.append(i)
        return "".join(out), offsets
