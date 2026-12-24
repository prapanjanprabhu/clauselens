"""Turn verified character spans into page numbers and highlight rectangles."""

from ..models import Block
from ..schemas import OccurrenceOut, Rect, SpanOut, VerificationOut
from .normalization import DocumentIndex
from .quote_verifier import Occurrence, verify_quote


def _rect(block: Block, start: int, end: int) -> Rect | None:
    if block.page_number is None:
        return None
    boxes = [b for b in block.data.get("xs", [])[start:end] if b]
    if not boxes:
        return None
    return Rect(
        page=block.page_number,
        x0=min(b[0] for b in boxes),
        x1=max(b[1] for b in boxes),
        top=block.data["top"],
        bottom=block.data["bottom"],
    )


def _occurrence(blocks: list[Block], occurrence: Occurrence) -> OccurrenceOut:
    spans, rects, pages = [], [], []
    for segment in occurrence.segments:
        block = blocks[segment.block]
        spans.append(SpanOut(block=block.ordinal, start=segment.start, end=segment.end))
        if rect := _rect(block, segment.start, segment.end):
            rects.append(rect)
        if block.page_number is not None and block.page_number not in pages:
            pages.append(block.page_number)
    return OccurrenceOut(text=occurrence.text, pages=pages, spans=spans, rects=rects)


def occurrence_for_blocks(blocks: list[Block]) -> OccurrenceOut:
    """Whole blocks as a highlightable location (used by comparison)."""
    rects = [r for b in blocks if (r := _rect(b, 0, len(b.text)))]
    return OccurrenceOut(
        text="\n".join(b.text for b in blocks),
        pages=sorted({b.page_number for b in blocks if b.page_number is not None}),
        spans=[SpanOut(block=b.ordinal, start=0, end=len(b.text)) for b in blocks],
        rects=rects,
    )


def verify_in_blocks(quote: str, blocks: list[Block]) -> VerificationOut:
    """`blocks` must be all blocks of exactly one document, in order."""
    texts = [b.text for b in blocks]
    skip = {i for i, b in enumerate(blocks) if b.data.get("furniture")}
    result = verify_quote(quote, texts, DocumentIndex(texts, skip))
    return VerificationOut(
        verified=result.verified,
        reason=result.reason,
        occurrences=[_occurrence(blocks, o) for o in result.occurrences],
    )
