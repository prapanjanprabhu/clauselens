"""Keyword (BM25) retrieval with an honest record of what was read."""

import math
import re
from collections import Counter

from .chunker import Chunk

_WORD = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")
_STOP = set(
    "a an and any are as at be been by can do does for from has have how i if in into is it its "
    "may me much my no not of on or our shall should so tell than that the their them then there "
    "these this those to under was we what when where which who will with would you your".split()
)


# Longest first. Only used to rank passages, so a rough stem is good enough.
_SUFFIXES = (
    "ification", "abilities", "ilities", "ability", "ations", "ation", "ality", "ments", "ment", "ities",
    "ility", "ated", "ates", "able", "ings", "ions", "ity", "ify", "ate", "ing", "ion", "ed",
    "es", "al", "le", "s", "e",
)


def _stem(word: str) -> str:
    """So that "terminate" finds "termination" and "pay" finds "payments"."""
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "s" and word.endswith("ss"):
                continue
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOP]


def rank(query: str, chunks: list[Chunk]) -> list[Chunk]:
    """Chunks that share at least one term with the query, best first."""
    documents = [Counter(tokens(c.text)) for c in chunks]
    if not documents:
        return []
    average = sum(sum(d.values()) for d in documents) / len(documents) or 1
    terms = set(tokens(query))
    frequency = {t: sum(1 for d in documents if t in d) for t in terms}
    scored = []
    for chunk, counts in zip(chunks, documents):
        length = sum(counts.values())
        score = 0.0
        for term in terms:
            tf = counts.get(term, 0)
            if tf:
                idf = math.log(1 + (len(documents) - frequency[term] + 0.5) / (frequency[term] + 0.5))
                score += idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * length / average))
        if score:
            scored.append((score, chunk))
    return [c for _, c in sorted(scored, key=lambda s: (-s[0], s[1].index))]


def select(query: str, chunks: list[Chunk], budget: int) -> list[Chunk]:
    """Everything if it fits the budget; otherwise the opening plus the best matches."""
    if sum(len(c.text) for c in chunks) <= budget:
        return chunks
    chosen = {0: chunks[0]}  # parties and definitions usually live here
    used = len(chunks[0].text)
    for chunk in rank(query, chunks):
        if chunk.index not in chosen and used + len(chunk.text) <= budget:
            chosen[chunk.index] = chunk
            used += len(chunk.text)
    return [chosen[i] for i in sorted(chosen)]
