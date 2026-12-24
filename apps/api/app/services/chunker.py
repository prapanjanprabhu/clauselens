"""Split a whole document into overlapping passages for retrieval.

Every readable block ends up in at least one chunk, so retrieval can reach the
last page as easily as the first.
"""

from dataclasses import dataclass

from .normalization import DocumentIndex

TARGET_CHARS = 1400
OVERLAP_CHARS = 250  # repeated at the start of the next chunk


@dataclass(frozen=True)
class Chunk:
    index: int
    text: str  # canonical text, so quotes copied from it verify
    blocks: tuple[int, ...]  # block ordinals
    pages: tuple[int, ...]


def chunk_blocks(blocks: list) -> list[Chunk]:
    """`blocks` are one document's Block rows in order."""
    usable = [b for b in blocks if not b.data.get("furniture")]
    chunks: list[Chunk] = []
    start = 0
    while start < len(usable):
        end, size = start, 0
        while end < len(usable) and (end == start or size + len(usable[end].text) <= TARGET_CHARS):
            size += len(usable[end].text) + 1
            end += 1
        part = usable[start:end]
        chunks.append(
            Chunk(
                index=len(chunks),
                text=DocumentIndex([b.text for b in part]).text,
                blocks=tuple(b.ordinal for b in part),
                pages=tuple(sorted({b.page_number for b in part if b.page_number is not None})),
            )
        )
        if end == len(usable):
            break
        # step back to overlap, but always move forward
        back, overlap = end, 0
        while back - 1 > start and overlap + len(usable[back - 1].text) <= OVERLAP_CHARS:
            back -= 1
            overlap += len(usable[back].text)
        start = back
    return chunks
