from urllib.parse import quote as url_quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import limits
from ..config import get_settings
from ..database import get_db
from ..models import Block, Conversation, Document, DocumentFile
from ..schemas import BlockOut, DocumentOut, QuoteIn, VerificationOut
from ..security import session_owner
from ..services import processing
from ..services.citations import verify_in_blocks
from ..services.extraction import ExtractionError
from ..services.validation import validate_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def owned_document(document_id: str, owner: str, db: Session) -> Document:
    """The only way routes load a document: another session's ID is a 404."""
    document = db.get(Document, document_id)
    if document is None or document.owner != owner:
        raise HTTPException(404, "Document not found.")
    return document


def ready_blocks(document: Document, db: Session) -> list[Block]:
    if document.status != "ready":
        raise HTTPException(409, "This document is not ready yet.")
    query = select(Block).where(Block.document_id == document.id).order_by(Block.ordinal)
    return list(db.scalars(query))


@router.post("", response_model=DocumentOut, status_code=202)
def upload(
    request: Request,
    file: UploadFile,
    owner: str = Depends(session_owner),
    db: Session = Depends(get_db),
):
    limits.check("upload_session", owner)
    limits.check("upload_address", limits.client_address(request))
    settings = get_settings()
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_mb} MB.")
    filename = (file.filename or "document").replace("\\", "/").rsplit("/", 1)[-1][-255:]
    try:
        kind = validate_upload(filename, data)
    except ExtractionError as error:
        raise HTTPException(422, str(error))
    count = db.scalar(select(func.count()).select_from(Document).where(Document.owner == owner))
    if count >= settings.max_documents_per_session:
        raise HTTPException(409, "Document limit reached. Delete a document first.")
    stored = select(func.coalesce(func.sum(Document.size_bytes), 0))
    if db.scalar(stored.where(Document.owner == owner)) + len(data) > limits.MAX_SESSION_BYTES:
        raise HTTPException(409, "Your storage limit is reached. Delete a document first.")
    if db.scalar(stored) + len(data) > limits.MAX_TOTAL_BYTES:
        raise HTTPException(507, "The demo's storage is full. Please try again later.")
    pending = select(func.count()).select_from(Document).where(Document.status.in_(["queued", "extracting"]))
    if db.scalar(pending) >= limits.MAX_PENDING_EXTRACTIONS:
        raise HTTPException(503, "The server is busy processing other files. Try again in a minute.")
    document = Document(owner=owner, filename=filename, kind=kind, size_bytes=len(data))
    db.add(document)
    db.flush()
    db.add(DocumentFile(document_id=document.id, content=data))
    db.commit()
    processing.enqueue(document.id)
    return document


@router.get("", response_model=list[DocumentOut])
def list_documents(owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    query = select(Document).where(Document.owner == owner).order_by(Document.created_at.desc())
    return list(db.scalars(query))


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    return owned_document(document_id, owner, db)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    db.delete(owned_document(document_id, owner, db))  # bytes and blocks cascade
    # Answers quote the document, so conversations that used it go too.
    for conversation in db.scalars(select(Conversation).where(Conversation.owner == owner)):
        if document_id in conversation.document_ids:
            db.delete(conversation)
    db.commit()


@router.get("/{document_id}/file")
def get_file(document_id: str, owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    document = owned_document(document_id, owner, db)
    stored = db.get(DocumentFile, document.id)
    return Response(
        stored.content,
        media_type=MEDIA_TYPES[document.kind],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{url_quote(document.filename)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{document_id}/blocks", response_model=list[BlockOut])
def get_blocks(document_id: str, owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    blocks = ready_blocks(owned_document(document_id, owner, db), db)
    return [
        BlockOut(
            ordinal=b.ordinal,
            kind=b.kind,
            page_number=b.page_number,
            text=b.text,
            heading=b.data.get("heading"),
            cell=b.data.get("cell"),
        )
        for b in blocks
    ]


@router.post("/{document_id}/verify-quote", response_model=VerificationOut)
def verify(document_id: str, body: QuoteIn, owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    blocks = ready_blocks(owned_document(document_id, owner, db), db)
    return verify_in_blocks(body.quote, blocks)
