from dataclasses import dataclass, field


class ExtractionError(Exception):
    """A problem with the file itself; the message is safe to show the user."""


@dataclass
class ExtractedBlock:
    text: str
    kind: str  # "line" (PDF) or "paragraph" (DOCX)
    page_number: int | None = None
    data: dict = field(default_factory=dict)


@dataclass
class PageInfo:
    number: int
    readable: bool


@dataclass
class ExtractedDocument:
    blocks: list[ExtractedBlock]
    page_count: int | None = None
    unreadable_pages: list[int] = field(default_factory=list)
