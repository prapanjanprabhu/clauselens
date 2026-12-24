"""Background extraction. Work is recoverable because the bytes are in the database."""

import logging
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import delete, select, update

from ..config import get_settings
from ..database import new_session
from ..models import Block, Document, DocumentFile
from .docx_extract import extract_docx
from .extraction import ExtractionError
from .pdf_extract import extract_pdf

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="extract")
MAX_ATTEMPTS = 2  # stops a file that crashes the server from looping forever


def _set(document_id: str, **values) -> None:
    with new_session() as db:
        db.execute(update(Document).where(Document.id == document_id).values(**values))
        db.commit()


def process_document(document_id: str) -> None:
    with new_session() as db:
        document = db.get(Document, document_id)
        stored = db.get(DocumentFile, document_id)
        if document is None or stored is None:
            return  # deleted while queued
        kind, content = document.kind, stored.content
        document.status, document.attempts = "extracting", document.attempts + 1
        db.commit()

    def progress(done: int, total: int) -> None:
        if done % 5 == 0 or done == total:
            _set(document_id, progress_done=done, progress_total=total)

    try:
        if kind == "pdf":
            result = extract_pdf(content, get_settings().max_pages, progress)
        else:
            result = extract_docx(content, progress)
        with new_session() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document is None:
                return
            db.execute(delete(Block).where(Block.document_id == document_id))
            db.add_all(
                Block(
                    document_id=document_id,
                    ordinal=i,
                    kind=b.kind,
                    page_number=b.page_number,
                    text=b.text.replace("\x00", ""),  # Postgres rejects NUL
                    data=b.data,
                )
                for i, b in enumerate(result.blocks)
            )
            document.status = "ready"
            document.page_count = result.page_count
            document.unreadable_pages = result.unreadable_pages
            db.commit()
    except ExtractionError as error:
        _set(document_id, status="failed", error=str(error))
    except Exception as error:
        # Log the type only: messages can quote document text.
        log.error("extraction failed for %s: %s", document_id, type(error).__name__)
        _set(document_id, status="failed", error="The document could not be processed.")


def enqueue(document_id: str) -> None:
    _pool.submit(process_document, document_id)


def resume_unfinished() -> None:
    """Re-run extraction interrupted by a restart (single API instance)."""
    with new_session() as db:
        pending = db.execute(
            select(Document.id, Document.attempts).where(Document.status.in_(["queued", "extracting"]))
        ).all()
    for document_id, attempts in pending:
        if attempts >= MAX_ATTEMPTS:
            _set(document_id, status="failed", error="Processing was interrupted repeatedly. Please upload a smaller file.")
        else:
            enqueue(document_id)
