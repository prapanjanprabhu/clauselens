"""Cheap checks on an upload before any parser touches it."""

import io
import zipfile

from .extraction import ExtractionError

MAX_ZIP_ENTRIES = 2000
MAX_ZIP_UNCOMPRESSED = 100 * 1024 * 1024
MAX_ZIP_RATIO = 200
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # legacy .doc or encrypted .docx


def validate_upload(filename: str, data: bytes) -> str:
    """Return "pdf" or "docx", or raise ExtractionError."""
    extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if extension not in ("pdf", "docx"):
        raise ExtractionError("Only PDF and DOCX files are supported.")
    if not data:
        raise ExtractionError("The file is empty.")
    if extension == "pdf":
        if b"%PDF-" not in data[:1024]:
            raise ExtractionError("The file is named .pdf but is not a PDF.")
        return "pdf"
    if data.startswith(OLE_MAGIC):
        raise ExtractionError("This file is password protected or an old .doc file. Save it as an unprotected .docx.")
    if not data.startswith(b"PK"):
        raise ExtractionError("The file is named .docx but is not a Word document.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except (zipfile.BadZipFile, NotImplementedError):
        raise ExtractionError("This Word file is damaged and could not be opened.")
    total = sum(e.file_size for e in entries)
    if len(entries) > MAX_ZIP_ENTRIES or total > MAX_ZIP_UNCOMPRESSED or total > MAX_ZIP_RATIO * len(data):
        raise ExtractionError("This Word file expands to an unsafe size and was rejected.")
    names = {e.filename for e in entries}
    if any(n.startswith(("/", "\\")) or ".." in n.split("/") for n in names):
        raise ExtractionError("This Word file contains unsafe paths and was rejected.")
    if "word/document.xml" not in names:
        raise ExtractionError("The file is a zip archive but not a Word document.")
    return "docx"
