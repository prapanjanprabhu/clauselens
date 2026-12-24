"""Split a document into clauses using its numbering and headings."""

import re
from dataclasses import dataclass

from .normalization import DocumentIndex

# "3. Term", "9.1 The Supplier", "Clause 4", but not "30 days" or "2.5 million".
_NUMBERED = re.compile(
    r"^\s*(?:(?:clause|article|section|schedule)\s+(?P<word>[0-9IVXA-Z]+(?:\.\d+)*)[.:)]?"
    r"|(?P<num>\d+(?:\.\d+)+\.?|\d+[.)])(?=\s+[A-Z\"\u201c(]))\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
MAX_TITLE = 70


@dataclass(frozen=True)
class Clause:
    number: str
    title: str
    text: str  # canonical text without the clause number
    blocks: tuple[int, ...]  # block ordinals


def _start(block) -> tuple[str, str] | None:
    """(number, rest of line) if this block opens a clause."""
    text = block.text.strip()
    match = _NUMBERED.match(text)
    # [a-z] ignores case above, so re-check that a numbered line opens with a capital
    if match and (match["word"] or not match["rest"] or not match["rest"][0].islower()):
        return (match["word"] or match["num"]).rstrip(".)"), match["rest"]
    all_caps = 3 <= len(text) <= MAX_TITLE and text.isupper() and not text.endswith((".", ",", ";"))
    if block.data.get("heading") or all_caps:
        return "", text
    return None


def _title(rest: str) -> str:
    head = re.split(r"(?<=[a-z])[.:]\s", rest.strip())[0].rstrip(".:")
    return head if len(head) <= MAX_TITLE and len(head.split()) <= 8 else ""


def split_clauses(blocks: list) -> list[Clause]:
    usable = [b for b in blocks if not b.data.get("furniture")]
    numbered = any(_start(b) for b in usable)
    groups: list[tuple[str, str, list]] = []
    for block in usable:
        start = _start(block)
        if start:
            groups.append((start[0], _title(start[1]), [block]))
        elif not groups or (not numbered and block.kind == "paragraph"):
            groups.append(("", "", [block]))  # unnumbered Word files: one per paragraph
        else:
            groups[-1][2].append(block)

    clauses = []
    for number, title, members in groups:
        text = DocumentIndex([b.text for b in members]).text
        if number:
            text = re.sub(rf"^(?:(?:clause|article|section|schedule)\s+)?{re.escape(number)}[.:)]?\s*", "", text, flags=re.I)
        clauses.append(Clause(number, title, text, tuple(b.ordinal for b in members)))
    return clauses
