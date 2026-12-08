"""Validation, hashing, deduplication and storage of incoming files."""
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.storage import get_storage
from app.models import Document


class IngestError(ValueError):
    """Message is safe to show to the user."""


@dataclass
class Ingested:
    document: Document
    duplicate: bool


TYPES = {"pdf": "pdf", "docx": "docx", "txt": "txt", "md": "md", "markdown": "md"}


def detect_type(filename: str, data: bytes) -> str:
    """The extension must agree with the content."""
    ext = TYPES.get(filename.rsplit(".", 1)[-1].lower() if "." in filename else "")
    if not ext:
        raise IngestError("Unsupported file type. Upload a PDF, DOCX, TXT or Markdown file.")
    if ext == "pdf" and b"%PDF-" not in data[:1024]:
        raise IngestError("This file has a .pdf extension but is not a PDF.")
    if ext == "docx":
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            infos = z.infolist()
        except zipfile.BadZipFile:
            raise IngestError("This file has a .docx extension but is not a Word document.") from None
        if "word/document.xml" not in z.namelist():
            raise IngestError("This file has a .docx extension but is not a Word document.")
        if sum(i.file_size for i in infos) > 400 * 2**20:
            raise IngestError("The document expands to an unsafe size.")
    if ext in ("txt", "md") and b"\x00" in data[:4096]:
        raise IngestError("This file contains binary data.")
    return ext


def ingest(db: Session, workspace_id: str, filename: str, data: bytes, *, origin="imported", source_url: str | None = None,
           source_identifier: str | None = None, retrieved_at: datetime | None = None, meta: dict | None = None) -> Ingested:
    s = get_settings()
    if not data:
        raise IngestError("The file is empty.")
    if len(data) > s.max_upload_mb * 2**20:
        raise IngestError(f"The file exceeds the {s.max_upload_mb} MB limit.")
    filename = re.sub(r"[^\w.\- ()]", "_", filename.replace("\\", "/").rsplit("/", 1)[-1])[-200:] or "document"
    ftype = detect_type(filename, data)
    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(Document).where(Document.workspace_id == workspace_id, Document.file_hash == digest))
    if existing:
        existing.duplicate_uploads += 1
        return Ingested(existing, True)
    key = f"{workspace_id}/originals/{digest}.{ftype}"
    get_storage().put(key, data)
    doc = Document(workspace_id=workspace_id, title=filename, filename=filename, file_type=ftype, file_hash=digest,
                   file_size=len(data), storage_key=key, origin=origin, source_url=source_url,
                   source_identifier=source_identifier, retrieved_at=retrieved_at, meta=meta or {})
    db.add(doc)
    db.flush()
    return Ingested(doc, False)
