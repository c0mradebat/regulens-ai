"""Background jobs. The processing_jobs table is the record; Celery (REDIS_URL) or one local thread executes it."""
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import session_scope, utcnow
from app.ingestion.service import IngestError
from app.models import DataSource, Document, EvaluationRun, ProcessingJob
from app.parsing.parser import ParseError

log = logging.getLogger("regulens.jobs")
_pool: ThreadPoolExecutor | None = None
PERMANENT = (ParseError, IngestError)  # retrying cannot help
BACKOFF = 2.0
STALE = timedelta(minutes=30)


def enqueue(db, workspace_id: str, kind: str, document_id: str | None = None, **args) -> ProcessingJob:
    """Idempotent: an equivalent job that is still queued or running is returned instead. Commits."""
    if document_id:
        live = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == document_id, ProcessingJob.kind == kind,
                                                     ProcessingJob.status.in_(["queued", "running"])))
        # A killed worker leaves its job "running". Past the limit it is treated as dead, so a retry can proceed.
        if live and live.status == "running" and live.started_at and utcnow() - live.started_at > STALE:
            live.status, live.error, live.finished_at = "failed", "The worker stopped before finishing", utcnow()
        elif live:
            db.commit()
            return live
    job = ProcessingJob(workspace_id=workspace_id, document_id=document_id, kind=kind, args=args)
    db.add(job)
    db.commit()
    dispatch(job.id)
    return job


def dispatch(job_id: str):
    s = get_settings()
    if s.app_env == "test":
        return  # tests call run_job directly
    if s.redis_url:
        from .celery_app import run_job_task

        run_job_task.delay(job_id)
        return
    global _pool
    _pool = _pool or ThreadPoolExecutor(1, thread_name_prefix="regulens-job")
    _pool.submit(_safe, job_id)


def _safe(job_id: str):
    try:
        run_job(job_id)
    except Exception:
        log.exception("Job %s crashed", job_id)


def recover():
    """Local mode: requeue work that a restart interrupted."""
    s = get_settings()
    if s.redis_url or s.app_env == "test":
        return
    with session_scope() as db:
        ids = list(db.scalars(select(ProcessingJob.id).where(ProcessingJob.status.in_(["queued", "running"])).order_by(ProcessingJob.created_at)))
        db.execute(update(ProcessingJob).where(ProcessingJob.id.in_(ids)).values(status="queued"))
    for i in ids:
        dispatch(i)


def _execute(kind: str, document_id: str | None, args: dict):
    if kind == "process_document":
        from app.services.pipeline import process_document

        process_document(document_id, **args)
    elif kind == "reextract":
        from app.observability.trace import Tracer
        from app.services.pipeline import _status, run_extraction

        with session_scope() as db:
            d = db.get(Document, document_id)
            ws, title = d.workspace_id, d.title
        tr = Tracer(ws, "document", f"Re-extraction: {title}", document_id)
        try:
            run_extraction(document_id, tr)
        except Exception as e:
            tr.finish("failed", str(e)[:2000])
            raise
        finally:
            _status(document_id, "completed")  # the earlier processed state remains valid
        tr.finish()
    elif kind == "evaluate":
        from app.evaluation.runner import run_evaluation

        run_evaluation(args["run_id"])
    elif kind == "sync_source":
        from app.ingestion.connectors import sync_source

        sync_source(args["source_id"])
    else:
        raise ValueError(f"Unknown job kind {kind}")


def run_job(job_id: str) -> str:
    while True:
        with session_scope() as db:
            # Atomic claim, so a job delivered twice runs once.
            claimed = db.execute(update(ProcessingJob).where(ProcessingJob.id == job_id, ProcessingJob.status == "queued").values(
                status="running", attempts=ProcessingJob.attempts + 1, started_at=utcnow())).rowcount
            if not claimed:
                return "skipped"
            j = db.get(ProcessingJob, job_id)
            kind, doc, args, attempts, limit = j.kind, j.document_id, j.args, j.attempts, j.max_attempts
        try:
            _execute(kind, doc, args)
            status, err = "completed", None
        except Exception as e:
            log.warning("Job %s attempt %s failed: %s", job_id, attempts, e)
            status = "failed" if isinstance(e, PERMANENT) or attempts >= limit else "queued"
            err = str(e)[:1000]
        with session_scope() as db:
            j = db.get(ProcessingJob, job_id)
            if j is None:
                return "deleted"
            j.status, j.error = status, err
            if status != "queued":
                j.finished_at = utcnow()
            if status == "failed" and kind == "evaluate" and (r := db.get(EvaluationRun, args["run_id"])):
                r.status, r.error = "failed", err
            if status == "failed" and kind == "sync_source" and (src := db.get(DataSource, args["source_id"])):
                src.status, src.last_error = "error", err
        if status != "queued":
            return status
        time.sleep(BACKOFF**attempts if get_settings().app_env != "test" else 0)
