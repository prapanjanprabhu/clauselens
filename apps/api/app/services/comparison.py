"""Align the clauses of two contracts and rank what changed. No model involved."""

import re
from collections import Counter
from difflib import SequenceMatcher

from .clauses import Clause

MATCH_THRESHOLD = 0.5
_SENSITIVE = re.compile(
    r"\b(liabilit|indemni|terminat|payment|fee|price|penalt|damages|warrant|confidential|"
    r"intellectual property|governing law|jurisdiction|renew|exclusiv|assign)", re.I)

_UNITS = dict(zip("one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                  "fifteen sixteen seventeen eighteen nineteen".split(), range(1, 20)))
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
_WORD_NUMBER = r"(?:(?:%s)(?:[- ](?:%s))?|%s)" % ("|".join(_TENS), "|".join(list(_UNITS)[:9]), "|".join(_UNITS))
_CURRENCY = r"(?:AED|USD|EUR|GBP|INR|SAR|QAR|Rs\.?|\$|\u20ac|\u00a3|\u20b9)"
_AMOUNT = re.compile(rf"(?:({_CURRENCY})\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s?({_CURRENCY}|dirhams?|dollars?|rupees?))(\s?(?:thousand|million|billion|lakh|crore)\b)?", re.I)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s?(?:%|per ?cent\b)", re.I)
_PERIOD = re.compile(rf"\b(?:(\d+)|({_WORD_NUMBER}))\)?\s*(?:\((\d+)\)\s*)?(business |calendar |working )?(hour|day|week|month|year)s?\b", re.I)
_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
_DATE = re.compile(rf"\b(\d{{1,2}}(?:st|nd|rd|th)? (?:{_MONTHS}),? \d{{4}}|(?:{_MONTHS}) \d{{1,2}},? \d{{4}}|\d{{4}}-\d\d-\d\d|\d{{1,2}}/\d{{1,2}}/\d{{2,4}})\b", re.I)
_MODAL = re.compile(r"\b(shall not|must not|may not|will not|shall|must|may|will|should)\b", re.I)
_LIMITER = re.compile(r"\b(not|no|never|unless|except|without|only|sole|solely|exclusive|non-exclusive|unlimited|irrevocable|reasonable|best efforts|immediately)\b", re.I)
_PARTY = re.compile(r"\b(Supplier|Customer|Client|Vendor|Buyer|Seller|Licensor|Licensee|Employer|Employee|Contractor|Company|Provider|Landlord|Tenant|either party|both parties|each party)\b", re.I)
_SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "lakh": 1e5, "crore": 1e7}


def _amounts(text: str) -> Counter:
    found = Counter()
    for c1, n1, n2, c2, scale in _AMOUNT.findall(text):
        value = float((n1 or n2).replace(",", "")) * _SCALE.get(scale.strip().lower(), 1)
        found[((c1 or c2).upper().rstrip("S"), value)] += 1
    return found


def _periods(text: str) -> Counter:
    found = Counter()
    for digits, words, bracketed, qualifier, unit in _PERIOD.findall(text):
        value = bracketed or digits
        if not value:
            parts = re.split(r"[- ]", words.lower())
            value = sum(_TENS.get(p, _UNITS.get(p, 0)) for p in parts)
        found[(int(value), (qualifier + unit).lower())] += 1
    return found


def _words(pattern: re.Pattern) -> callable:
    return lambda text: Counter(m.lower() for m in pattern.findall(text))


def _money(item) -> str:
    return f"{item[0]} {item[1]:,.0f}" if item[1] == int(item[1]) else f"{item[0]} {item[1]:,.2f}"


def _period(item) -> str:
    return f"{item[0]} {item[1]}{'' if item[0] == 1 else 's'}"


# (label, extractor, formatter)
_CHECKS = [
    ("Amount", _amounts, _money),
    ("Percentage", _words(_PERCENT), lambda v: f"{v}%"),
    ("Time period", _periods, _period),
    ("Date", _words(_DATE), str),
    ("Obligation wording", _words(_MODAL), str),
    ("Limiting words", _words(_LIMITER), str),
    ("Party references", _words(_PARTY), str),
]


def substantive_changes(old: str, new: str) -> list[str]:
    reasons = []
    for label, extract, show in _CHECKS:
        before, after = extract(old), extract(new)
        gone, came = list((before - after).elements()), list((after - before).elements())
        if not gone and not came:
            continue
        text = f"{label} changed: {', '.join(map(show, gone)) or 'none'} \u2192 {', '.join(map(show, came)) or 'none'}"
        if label == "Amount" and len(gone) == 1 and len(came) == 1 and gone[0][0] == came[0][0] and gone[0][1]:
            ratio = came[0][1] / gone[0][1]
            text += f" ({ratio:g}\u00d7 higher)" if ratio >= 2 else f" ({(ratio - 1) * 100:+.0f}%)"
        reasons.append(text)
    return reasons


def word_diff(old: str, new: str) -> tuple[list[dict], list[dict]]:
    """Each side as runs of words, flagged where they differ."""
    a, b = old.split(), new.split()
    before, after = [], []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if i2 > i1:
            before.append({"text": " ".join(a[i1:i2]), "changed": tag != "equal"})
        if j2 > j1:
            after.append({"text": " ".join(b[j1:j2]), "changed": tag != "equal"})
    return before, after


def align(old: list[Clause], new: list[Clause]) -> list[tuple[int | None, int | None]]:
    """Best one-to-one pairing; unpaired clauses are removed or added."""
    old_words, new_words = [c.text.lower().split() for c in old], [c.text.lower().split() for c in new]
    new_sets = [set(w) for w in new_words]
    candidates = []
    for i, a in enumerate(old):
        a_set = set(old_words[i])
        for j, b in enumerate(new):
            same_title = bool(a.title) and a.title.lower() == b.title.lower()
            same_number = bool(a.number) and a.number == b.number
            union = len(a_set | new_sets[j]) or 1
            if not (same_title or same_number) and len(a_set & new_sets[j]) / union < 0.2:
                continue  # too different to be worth the slower comparison
            score = SequenceMatcher(None, old_words[i], new_words[j], autojunk=False).ratio()
            score += 0.25 * same_title + 0.1 * same_number
            if score >= MATCH_THRESHOLD:
                candidates.append((score, i, j))
    partner: dict[int, int] = {}
    taken: set[int] = set()
    for _score, i, j in sorted(candidates, key=lambda c: (-c[0], abs(c[1] - c[2]))):
        if i not in partner and j not in taken:
            partner[i] = j
            taken.add(j)
    pairs = [(i, partner.get(i)) for i in range(len(old))]
    return pairs + [(None, j) for j in range(len(new)) if j not in taken]


def compare(old: list[Clause], new: list[Clause]) -> tuple[list[dict], int]:
    """(changes sorted by significance, number of unchanged clauses)."""
    changes, unchanged = [], 0
    for i, j in align(old, new):
        before = None if i is None else old[i]
        after = None if j is None else new[j]
        if before and after:
            if before.text == after.text:
                unchanged += 1
                continue
            reasons = substantive_changes(before.text, after.text)
            if reasons:
                kind, significance = "changed", "high"
            else:
                sensitive = _SENSITIVE.search(before.text + " " + after.text)
                similar = SequenceMatcher(None, before.text.lower(), after.text.lower(), autojunk=False).ratio()
                significance = "medium" if sensitive and similar < 0.9 else "low"
                kind = "changed"
                reasons = ["Wording changed; no change to amounts, periods, dates or obligation words was detected."]
            parts = word_diff(before.text, after.text)
        else:
            clause = before or after
            kind = "removed" if before else "added"
            important = _SENSITIVE.search(clause.text) or _amounts(clause.text) or _periods(clause.text)
            significance = "high" if important else "medium"
            reasons = [f"Clause {kind}."]
            parts = tuple([{"text": c.text, "changed": True}] if c else [] for c in (before, after))
        changes.append(
            {"type": kind, "significance": significance, "reasons": reasons,
             "old": before, "new": after, "old_parts": parts[0], "new_parts": parts[1]}
        )
    rank = {"high": 0, "medium": 1, "low": 2}
    changes.sort(key=lambda c: rank[c["significance"]])  # stable: document order within a level
    return changes, unchanged


SUMMARY_LIMIT = 8
_REASON = re.compile(r"^(.*?) changed: (.*?) \u2192 (.*?)( \([^()]*\))?$")


def _name(clause: Clause) -> str:
    if clause.title:
        return f"{clause.title} (clause {clause.number})" if clause.number else clause.title
    if clause.number:
        return f"Clause {clause.number}"
    words = clause.text.split()
    return f"\u201c{' '.join(words[:8])}{'\u2026' if len(words) > 8 else ''}\u201d"


def _sentence(reason: str) -> str:
    match = _REASON.match(reason)
    if not match:
        return reason
    label, before, after, extra = match.groups()
    if before == "none":
        return f"{label.lower()} added: {after}"
    if after == "none":
        return f"{label.lower()} removed: {before}"
    return f"{label.lower()} changed from {before} to {after}{extra or ''}"


def summarize(changes: list[dict]) -> list[str]:
    """Plain sentences about what changed, built only from the detected differences."""
    if not changes:
        return ["No differences were found between the two contracts."]
    substantive, wording = [], 0
    for change in changes:
        clause = change["new"] or change["old"]
        if change["type"] != "changed":
            verb = "was added" if change["type"] == "added" else "was removed"
            substantive.append(f"{_name(clause)} {verb}.")
        elif any(_REASON.match(r) for r in change["reasons"]):
            substantive.append(f"{_name(clause)}: {'; '.join(map(_sentence, change['reasons']))}.")
        else:
            wording += 1
    lines = substantive[:SUMMARY_LIMIT]
    if len(substantive) > SUMMARY_LIMIT:
        lines.append(f"{len(substantive) - SUMMARY_LIMIT} more clauses changed in substance; see the list below.")
    if wording:
        clauses = "clause was" if wording == 1 else "clauses were"
        lines.append(
            f"{wording} {clauses} reworded with no detected change to amounts, periods, dates or obligations."
        )
    return lines
