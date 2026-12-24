from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    kind: str
    size_bytes: int
    status: str
    error: str | None
    page_count: int | None
    progress_done: int
    progress_total: int
    unreadable_pages: list[int]
    created_at: datetime


class BlockOut(BaseModel):
    ordinal: int
    kind: str
    page_number: int | None
    text: str
    heading: int | None = None
    cell: dict | None = None


class QuoteIn(BaseModel):
    quote: str = Field(min_length=1, max_length=2000)


class Rect(BaseModel):
    page: int
    x0: float
    x1: float
    top: float
    bottom: float


class SpanOut(BaseModel):
    block: int
    start: int
    end: int


class OccurrenceOut(BaseModel):
    text: str
    pages: list[int]
    spans: list[SpanOut]
    rects: list[Rect]


class VerificationOut(BaseModel):
    verified: bool
    reason: str | None
    occurrences: list[OccurrenceOut]


class ConversationIn(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=5)
    title: str = Field(default="", max_length=500)


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    document_ids: list[str]
    created_at: datetime


class QuestionIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    research: bool = False  # let the model choose tools


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    status: str
    segments: list[dict]
    coverage: list[dict]
    error: str | None


class CompareIn(BaseModel):
    old_id: str
    new_id: str


class DiffPart(BaseModel):
    text: str
    changed: bool


class ClauseSide(BaseModel):
    number: str
    title: str
    parts: list[DiffPart]
    location: OccurrenceOut


class ChangeOut(BaseModel):
    type: str  # added | removed | changed
    significance: str  # high | medium | low
    reasons: list[str]
    old: ClauseSide | None
    new: ClauseSide | None


class CompareOut(BaseModel):
    unchanged: int
    summary: list[str]
    warnings: list[str]
    changes: list[ChangeOut]
