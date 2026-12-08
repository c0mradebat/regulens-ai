import logging

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, or_, select

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.security import UnsafeURL, fetch_public_url
from app.core.storage import get_storage
from app.graph import store
from app.ingestion.service import IngestError, ingest
from app.models import Document, DocumentNode, DocumentPage, ExecutionTrace, ProcessingJob, RegulatoryObligation, RegulatorySignal
from app.retrieval import hybrid
from app.schemas import DocumentOut, NodeOut, Page, SignalOut, UploadResult, UrlIn
from app.services.audit import audit
from app.workers.queue import enqueue

from .deps import DB, Admin, Analyst, Viewer, owned

log = logging.getLogger("regulens")
router = APIRouter(prefix="/documents", tags=["documents"])


def out(db, docs) -> list[DocumentOut]:
    counts = dict(db.execute(select(RegulatorySignal.document_id, func.count()).where(
        RegulatorySignal.document_id.in_([d.id for d in docs]), RegulatorySignal.superseded.is_(False)).group_by(RegulatorySignal.document_id)).all())
    return [DocumentOut.model_validate(d).model_copy(update={"signal_count": counts.get(d.id, 0)}) for d in docs]


@router.post("/upload", response_model=list[UploadResult], status_code=202)
def upload(user: Analyst, db: DB, files: list[UploadFile] = File(...)):
    """Store files and queue processing. Files are reported individually, so one bad file does not block the rest."""
    if len(files) > 20:
        raise HTTPException(413, "Upload at most 20 files at a time")
    limit, res = get_settings().max_upload_mb * 2**20, []
    for f in files:
        name = f.filename or "document"
        try:
            r = ingest(db, user.workspace_id, name, f.file.read(limit + 1))
            audit(db, user, "document.duplicate" if r.duplicate else "document.uploaded", "document", r.document.id, filename=name)
            db.commit()
            if not r.duplicate:
                enqueue(db, user.workspace_id, "process_document", r.document.id)
            res.append(UploadResult(filename=name, document=out(db, [r.document])[0], duplicate=r.duplicate))
        except IngestError as e:
            db.rollback()
            res.append(UploadResult(filename=name, error=str(e)))
    return res


@router.post("/import-url", response_model=UploadResult, status_code=202)
def import_url(body: UrlIn, user: Analyst, db: DB):
    try:
        data, ctype, final = fetch_public_url(body.url, get_settings().max_upload_mb * 2**20)
        name = final.split("?")[0].rstrip("/").rsplit("/", 1)[-1] or "document"
        if data[:5] == b"%PDF-" and not name.lower().endswith(".pdf"):
            name += ".pdf"
        elif "." not in name and "text/plain" in ctype:
            name += ".txt"
        r = ingest(db, user.workspace_id, name, data, source_url=body.url, retrieved_at=utcnow())
    except (UnsafeURL, IngestError) as e:
        raise HTTPException(422, str(e)) from None
    except Exception as e:
        raise HTTPException(502, f"The document could not be downloaded ({type(e).__name__})") from None
    audit(db, user, "document.imported", "document", r.document.id, url=body.url)
    db.commit()
    if not r.duplicate:
        enqueue(db, user.workspace_id, "process_document", r.document.id)
    return UploadResult(filename=name, document=out(db, [r.document])[0], duplicate=r.duplicate)


@router.get("", response_model=Page[DocumentOut])
def list_documents(user: Viewer, db: DB, q: str = "", status: str = "", jurisdiction: str = "", agency: str = "", origin: str = "", file_type: str = "",
                   page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    stmt = select(Document).where(Document.workspace_id == user.workspace_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(*[c.ilike(like) for c in (Document.title, Document.filename, Document.facility_name, Document.company_name, Document.permit_number, Document.agency)]))
    for col, v in ((Document.status, status), (Document.jurisdiction, jurisdiction), (Document.agency, agency), (Document.origin, origin), (Document.file_type, file_type)):
        if v:
            stmt = stmt.where(col == v)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Document.publication_date.desc().nulls_last(), Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=out(db, rows), total=total, page=page, page_size=page_size)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, user: Viewer, db: DB):
    return out(db, [owned(db, Document, document_id, user)])[0]


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, user: Admin, db: DB):
    d = owned(db, Document, document_id, user)
    audit(db, user, "document.deleted", "document", d.id, title=d.title)
    key, prefix = d.storage_key, f"{d.workspace_id}/artifacts/{d.file_hash}"
    gone = store.remove_document(db, user.workspace_id, d.id)
    db.delete(d)
    db.commit()
    # The row is gone; a failure while clearing a derived copy must not bring it back.
    for step in (lambda: hybrid.delete_document(document_id), lambda: store.project_removal(gone),
                 lambda: [get_storage().delete(k) for k in (key, f"{prefix}/parsed.json", f"{prefix}/tree.json", f"{prefix}/document.md")]):
        try:
            step()
        except Exception:
            log.exception("Cleanup after deleting document %s failed", document_id)


@router.post("/{document_id}/process", status_code=202)
def process(document_id: str, user: Analyst, db: DB, mode: str = Query("resume", pattern="^(resume|reextract|full)$")):
    """resume: continue from the failed stage. reextract: rerun retrieval and extraction on the cached tree. full: parse again."""
    d = owned(db, Document, document_id, user)
    if mode == "reextract" and d.status != "completed":
        raise HTTPException(409, "The document must finish processing first")
    audit(db, user, f"document.{mode}", "document", d.id)
    if mode == "reextract":
        job = enqueue(db, user.workspace_id, "reextract", d.id)
    else:
        job = enqueue(db, user.workspace_id, "process_document", d.id, **({"force": True} if mode == "full" else {}))
    return {"job_id": job.id, "status": job.status}


@router.get("/{document_id}/tree", response_model=list[NodeOut])
def tree(document_id: str, user: Viewer, db: DB):
    owned(db, Document, document_id, user)
    return db.scalars(select(DocumentNode).where(DocumentNode.document_id == document_id).order_by(DocumentNode.position)).all()


@router.get("/{document_id}/signals", response_model=list[SignalOut])
def signals(document_id: str, user: Viewer, db: DB):
    owned(db, Document, document_id, user)
    return db.scalars(select(RegulatorySignal).where(RegulatorySignal.document_id == document_id, RegulatorySignal.superseded.is_(False))
                      .order_by(RegulatorySignal.impact_score.desc())).all()


@router.get("/{document_id}/activity")
def activity(document_id: str, user: Viewer, db: DB):
    owned(db, Document, document_id, user)
    jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.document_id == document_id).order_by(ProcessingJob.created_at.desc())).all()
    tr = db.scalars(select(ExecutionTrace).where(ExecutionTrace.document_id == document_id).order_by(ExecutionTrace.created_at.desc())).all()
    obs = db.scalars(select(RegulatoryObligation).where(RegulatoryObligation.document_id == document_id).order_by(RegulatoryObligation.page)).all()
    return {"jobs": [{"id": j.id, "kind": j.kind, "status": j.status, "attempts": j.attempts, "error": j.error, "created_at": j.created_at} for j in jobs],
            "traces": [{"id": t.id, "name": t.name, "status": t.status, "created_at": t.created_at} for t in tr],
            "obligations": [{"id": o.id, "text": o.text, "page": o.page, "deadline": o.deadline} for o in obs]}


@router.get("/{document_id}/pages/{number}")
def page_text(document_id: str, number: int, user: Viewer, db: DB):
    owned(db, Document, document_id, user)
    p = db.scalar(select(DocumentPage).where(DocumentPage.document_id == document_id, DocumentPage.number == number))
    if not p:
        raise HTTPException(404, "Page not found")
    return {"number": p.number, "text": p.text, "ocr": p.ocr}


def _pdf(d: Document, number: int):
    import pymupdf

    if d.file_type != "pdf":
        raise HTTPException(404, "Page images exist only for PDF documents")
    doc = pymupdf.open(stream=get_storage().get(d.storage_key), filetype="pdf")
    if not 1 <= number <= doc.page_count:
        raise HTTPException(404, "Page not found")
    return doc, doc[number - 1]


@router.get("/{document_id}/pages/{number}/image")
def page_image(document_id: str, number: int, user: Viewer, db: DB):
    doc, pg = _pdf(owned(db, Document, document_id, user), number)
    png = pg.get_pixmap(dpi=130).tobytes("png")
    doc.close()
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{document_id}/pages/{number}/highlights")
def highlights(document_id: str, number: int, user: Viewer, db: DB, quote: str = Query(min_length=2, max_length=4000)):
    """Rectangles for a quotation as fractions of the page. Empty when the page has no text layer."""
    doc, pg = _pdf(owned(db, Document, document_id, user), number)
    if " | " in quote:
        cells = [c for c in quote.split(" | ") if c.strip()]
        rects, first = [], pg.search_for(cells[0]) if cells else []
        # A table row: keep the cell matches on the same line as the row label.
        for r in first:
            row = [x for c in cells for x in pg.search_for(c) if abs(x.y0 - r.y0) < 6]
            if len(row) > len(rects):
                rects = row
    else:
        rects = pg.search_for(quote)
        if not rects:
            from app.parsing.text import sentences

            rects = [r for s in sentences(quote.replace("\n", " ")) for r in pg.search_for(s)]
    w, h = pg.rect.width, pg.rect.height
    res = [{"x": r.x0 / w, "y": r.y0 / h, "w": r.width / w, "h": r.height / h} for r in rects]
    doc.close()
    return res


@router.get("/{document_id}/file")
def original(document_id: str, user: Viewer, db: DB):
    d = owned(db, Document, document_id, user)
    mt = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}.get(d.file_type, "text/plain; charset=utf-8")
    return Response(get_storage().get(d.storage_key), media_type=mt, headers={
        "Content-Disposition": f'{"inline" if d.file_type == "pdf" else "attachment"}; filename="{d.filename.encode("ascii", "replace").decode()}"',
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"})
