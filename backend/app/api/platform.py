"""Authentication, evaluation, data sources, settings."""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.security import COOKIE, UnsafeURL, client_ip, create_token, hash_password, limiter, verify_password
from app.graph.store import neo4j_driver
from app.ingestion.connectors import FETCHERS, ensure_sources, import_record
from app.ingestion.service import IngestError
from app.models import (AnalystFeedback, AuditEvent, DataSource, Document, EvaluationDataset, EvaluationResult, EvaluationRun, Organization, ProcessingJob, SourceRecord, User, Workspace)
from app.retrieval import hybrid, vectorless
from app.retrieval.embeddings import embedding_id
from app.schemas import EvalIn, LoginIn, MeOut, SourcePatch, TaxonomyIn, UserIn, UserOut, UserPatch, WorkspacePatch
from app.services import scoring, taxonomy
from app.services.audit import audit
from app.workers.queue import enqueue

from .deps import DB, Admin, Analyst, Viewer, owned

router = APIRouter()
DEMO_EMAIL = "analyst@demo.regulens.example"
_DUMMY = hash_password("timing-equalizer")


# ------------------------------------------------------------------ auth
def _me(db, u) -> MeOut:
    w = db.get(Workspace, u.workspace_id)
    return MeOut(**UserOut.model_validate(u).model_dump(), workspace=w.name, organization=db.get(Organization, w.organization_id).name)


def _start(db, u, response: Response):
    tok = create_token(u)
    s = get_settings()
    response.set_cookie(COOKIE, tok, httponly=True, samesite="lax", secure=s.app_env == "production", max_age=s.access_token_minutes * 60, path="/")
    audit(db, u, "auth.login", "user", u.id)
    db.commit()
    return {"access_token": tok, "token_type": "bearer", "user": _me(db, u)}


@router.get("/auth/config", tags=["auth"])
def auth_config():
    return {"demo_mode": get_settings().demo_mode}


@router.post("/auth/login", tags=["auth"])
def login(body: LoginIn, request: Request, response: Response, db: DB):
    if not limiter.check(f"login:{client_ip(request)}:{body.email.lower()}", get_settings().login_rate_limit_per_minute):
        raise HTTPException(429, "Too many sign-in attempts. Wait a minute and try again.")
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    ok = verify_password(body.password, u.password_hash if u else _DUMMY)
    if not u or not ok or not u.active:
        raise HTTPException(401, "The email or password is incorrect")
    return _start(db, u, response)


@router.post("/auth/demo", tags=["auth"])
def demo_login(response: Response, db: DB, role: str = Query("admin", pattern="^(admin|analyst|viewer)$")):
    if not get_settings().demo_mode:
        raise HTTPException(404, "Demo mode is off")
    u = db.scalar(select(User).where(User.email == DEMO_EMAIL.replace("analyst", role)))
    if not u:
        raise HTTPException(409, "Demo data has not been seeded. Run: python -m app.seed")
    return _start(db, u, response)


@router.post("/auth/logout", tags=["auth"], status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")


@router.get("/auth/me", tags=["auth"], response_model=MeOut)
def me(user: Viewer, db: DB):
    return _me(db, user)


# ------------------------------------------------------------------ evaluation
def _run(r: EvaluationRun):
    return {k: getattr(r, k) for k in ("id", "dataset_id", "status", "config", "metrics", "regressions", "error", "duration_ms", "created_at")}


@router.get("/evaluations", tags=["evaluation"])
def evaluations(user: Viewer, db: DB):
    runs = db.scalars(select(EvaluationRun).where(EvaluationRun.workspace_id == user.workspace_id).order_by(EvaluationRun.created_at.desc()).limit(50))
    ds = db.scalars(select(EvaluationDataset).where(EvaluationDataset.workspace_id == user.workspace_id))
    return {"runs": [_run(r) for r in runs], "datasets": [{"id": d.id, "name": d.name, "description": d.description, "items": len(d.items),
            "questions": sum(i["kind"] == "retrieval" for i in d.items), "documents": sum(i["kind"] == "extraction" for i in d.items)} for d in ds]}


@router.post("/evaluations/run", tags=["evaluation"], status_code=202)
def run_eval(body: EvalIn, user: Analyst, db: DB):
    owned(db, EvaluationDataset, body.dataset_id, user)
    if db.scalar(select(EvaluationRun).where(EvaluationRun.workspace_id == user.workspace_id, EvaluationRun.status.in_(["queued", "running"]))):
        raise HTTPException(409, "An evaluation is already running")
    r = EvaluationRun(workspace_id=user.workspace_id, dataset_id=body.dataset_id, config={"k": body.k, "note": body.note})
    db.add(r)
    audit(db, user, "evaluation.started", "evaluation", None, k=body.k)
    db.commit()
    enqueue(db, user.workspace_id, "evaluate", run_id=r.id)
    return _run(r)


@router.get("/evaluations/{run_id}", tags=["evaluation"])
def evaluation(run_id: str, user: Viewer, db: DB):
    r = owned(db, EvaluationRun, run_id, user)
    res = db.scalars(select(EvaluationResult).where(EvaluationResult.run_id == r.id).order_by(EvaluationResult.item_id))
    return {**_run(r), "results": [{"item_id": x.item_id, "strategy": x.strategy, "metrics": x.metrics, "detail": x.detail} for x in res]}


# ------------------------------------------------------------------ sources
def freshness(at: datetime | None) -> str:
    if not at:
        return "never"
    h = (utcnow() - at).total_seconds() / 3600
    return "fresh" if h < 24 else "aging" if h < 24 * 7 else "stale"


def _source(db, s: DataSource):
    n, last = s.records_retrieved, s.last_synced_at
    if s.kind not in FETCHERS:
        q = select(func.count(), func.max(Document.created_at)).where(Document.workspace_id == s.workspace_id, Document.origin != "synthetic", Document.source_identifier.is_(None),
                                                                     Document.source_url.is_(None) if s.kind == "manual" else Document.source_url.is_not(None))
        n, last = db.execute(q).one()
        if last is not None and last.tzinfo is None:
            from datetime import timezone

            last = last.replace(tzinfo=timezone.utc)
    return {"id": s.id, "kind": s.kind, "name": s.name, "description": s.description, "config": s.config, "status": s.status, "last_synced_at": last,
            "last_error": s.last_error, "records_retrieved": n, "freshness": freshness(last), "syncable": s.kind in FETCHERS,
            "needs_configuration": s.kind == "sec_edgar" and not get_settings().sec_user_agent}


@router.get("/sources", tags=["sources"])
def sources(user: Viewer, db: DB):
    ensure_sources(db, user.workspace_id)
    db.commit()
    return [_source(db, s) for s in db.scalars(select(DataSource).where(DataSource.workspace_id == user.workspace_id).order_by(DataSource.name))]


@router.get("/sources/{source_id}/status", tags=["sources"])
def source_status(source_id: str, user: Viewer, db: DB):
    return _source(db, owned(db, DataSource, source_id, user))


@router.patch("/sources/{source_id}", tags=["sources"])
def configure_source(source_id: str, body: SourcePatch, user: Analyst, db: DB):
    s = owned(db, DataSource, source_id, user)
    cfg = {k: v for k, v in body.config.items() if k in s.config and isinstance(v, (str, int)) and len(str(v)) <= 200}
    try:
        if "limit" in cfg:
            cfg["limit"] = max(1, min(100, int(cfg["limit"])))
    except ValueError:
        raise HTTPException(422, "Limit must be a number") from None
    s.config = {**s.config, **cfg}
    audit(db, user, "source.configured", "source", s.id, config=s.config)
    db.commit()
    return _source(db, s)


@router.post("/sources/{source_id}/sync", tags=["sources"], status_code=202)
def sync(source_id: str, user: Analyst, db: DB):
    s = owned(db, DataSource, source_id, user)
    if s.kind not in FETCHERS:
        raise HTTPException(422, "This source is import-only")
    if s.kind == "sec_edgar" and not get_settings().sec_user_agent:
        raise HTTPException(422, "Set SEC_USER_AGENT on the server to a contact you are willing to share with the SEC")
    if s.status == "syncing":
        raise HTTPException(409, "A synchronization is already running")
    s.status, s.last_error = "syncing", None
    audit(db, user, "source.sync", "source", s.id)
    db.commit()
    enqueue(db, user.workspace_id, "sync_source", source_id=s.id)
    return _source(db, s)


@router.get("/sources/{source_id}/records", tags=["sources"])
def records(source_id: str, user: Viewer, db: DB):
    owned(db, DataSource, source_id, user)
    rows = db.scalars(select(SourceRecord).where(SourceRecord.source_id == source_id).order_by(SourceRecord.publication_date.desc().nulls_last(), SourceRecord.title).limit(100))
    return [{"id": r.id, "identifier": r.identifier, "title": r.title, "summary": r.summary, "authority": r.authority, "url": r.url, "publication_date": r.publication_date,
             "retrieved_at": r.retrieved_at, "attribution": r.attribution, "document_id": r.document_id, "importable": bool(r.payload.get("pdf_url"))} for r in rows]


@router.post("/sources/records/{record_id}/import", tags=["sources"], status_code=202)
def import_one(record_id: str, user: Analyst, db: DB):
    r = owned(db, SourceRecord, record_id, user)
    try:
        res = import_record(db, r)
    except (IngestError, UnsafeURL) as e:
        raise HTTPException(422, str(e)) from None
    except Exception as e:
        raise HTTPException(502, f"The document could not be downloaded ({type(e).__name__})") from None
    audit(db, user, "document.imported", "document", res.document.id, identifier=r.identifier)
    db.commit()
    if not res.duplicate:
        enqueue(db, user.workspace_id, "process_document", res.document.id)
    return {"document_id": res.document.id, "duplicate": res.duplicate}


# ------------------------------------------------------------------ settings
@router.get("/settings", tags=["settings"])
def read_settings(user: Viewer, db: DB):
    w, s = db.get(Workspace, user.workspace_id), get_settings()
    cfg = w.settings or {}
    hy, vl = {**hybrid.DEFAULTS, **(cfg.get("hybrid") or {})}, {**vectorless.DEFAULTS, **(cfg.get("vectorless") or {})}
    try:
        graph = "Neo4j" if neo4j_driver() else "SQL graph store"
    except Exception:
        graph = "Neo4j (unreachable, using SQL)"
    return {"workspace": {"id": w.id, "name": w.name, "organization": db.get(Organization, w.organization_id).name, "created_at": w.created_at},
            "providers": [{"name": "Language model", "value": s.llm_model if s.llm_enabled else "Not configured", "detail": "Structured extraction and answers" if s.llm_enabled else "Rule extraction and quoted answers are in use. Set LLM_MODEL with LLM_API_KEY or LLM_BASE_URL.", "ok": s.llm_enabled},
                          {"name": "Embeddings", "value": embedding_id(), "detail": "EMBEDDING_PROVIDER, EMBEDDING_MODEL", "ok": True},
                          {"name": "Reranker", "value": s.reranker_model if s.reranker != "none" else "Off", "detail": "RERANKER, RERANKER_MODEL", "ok": s.reranker != "none"},
                          {"name": "Parser", "value": s.parser, "detail": "PARSER, with Tesseract OCR for scans", "ok": True},
                          {"name": "Vector index", "value": "Qdrant server" if s.qdrant_url else "Qdrant (embedded)", "detail": "QDRANT_URL", "ok": True},
                          {"name": "Knowledge graph", "value": graph, "detail": "NEO4J_URI", "ok": "unreachable" not in graph},
                          {"name": "Database", "value": s.database_url.split(":")[0], "detail": "DATABASE_URL", "ok": True},
                          {"name": "Job queue", "value": "Celery + Redis" if s.redis_url else "In-process worker", "detail": "REDIS_URL", "ok": True},
                          {"name": "LLM tracing", "value": "Langfuse" if s.langfuse_public_key else "Built-in traces", "detail": "LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY", "ok": True}],
            "scoring": {**scoring.DEFAULTS, **(cfg.get("scoring") or {})},
            "retrieval": {"top_k": hy["top_k"], "candidates": hy["candidates"], "rrf_k": hy["rrf_k"], "rerank": hy["rerank"], "min_relevance": hy["min_relevance"],
                          "vectorless_min_score": vl["min_score"], "vectorless_top_k": vl["top_k"]}}


@router.patch("/settings", tags=["settings"])
def write_settings(body: WorkspacePatch, user: Admin, db: DB):
    w = db.get(Workspace, user.workspace_id)
    cfg = dict(w.settings or {})
    if body.name:
        w.name = body.name
    if body.scoring:
        b = body.scoring.bands
        if not b.critical > b.high > b.medium:
            raise HTTPException(422, "Thresholds must descend: critical, high, medium")
        if abs(sum(body.scoring.weights.model_dump().values()) - 1) > 0.01:
            raise HTTPException(422, "Weights must add up to 1")
        cfg["scoring"] = body.scoring.model_dump()
    if body.retrieval:
        r = body.retrieval
        cfg["hybrid"] = {"top_k": r.top_k, "candidates": r.candidates, "rrf_k": r.rrf_k, "rerank": r.rerank, "min_relevance": r.min_relevance}
        cfg["vectorless"] = {"min_score": r.vectorless_min_score, "top_k": r.vectorless_top_k}
    w.settings = cfg
    audit(db, user, "settings.updated", "workspace", w.id, **body.model_dump(exclude_none=True))
    db.commit()
    return read_settings(user, db)


@router.get("/taxonomy", tags=["settings"])
def get_taxonomy(user: Viewer, db: DB):
    cur = taxonomy.active(db, user.workspace_id)
    people = {u.id: u.name for u in db.scalars(select(User).where(User.workspace_id == user.workspace_id))}
    return {"version": cur.version, "content": cur.content, "versions": [{"version": v.version, "note": v.note, "by": people.get(v.created_by), "created_at": v.created_at, "active": v.id == cur.id}
                                                                        for v in taxonomy.versions(db, user.workspace_id)]}


@router.get("/taxonomy/{version}", tags=["settings"])
def get_taxonomy_version(version: int, user: Viewer, db: DB):
    v = next((v for v in taxonomy.versions(db, user.workspace_id) if v.version == version), None)
    if not v:
        raise HTTPException(404, "Taxonomy version not found")
    return {"version": v.version, "content": v.content, "note": v.note}


@router.put("/taxonomy", tags=["settings"])
def put_taxonomy(body: TaxonomyIn, user: Admin, db: DB):
    try:
        v = taxonomy.save(db, user.workspace_id, body.content, body.note, user.id)
    except taxonomy.TaxonomyError as e:
        raise HTTPException(422, str(e)) from None
    audit(db, user, "taxonomy.updated", "taxonomy", v.id, version=v.version, note=body.note)
    db.commit()
    return get_taxonomy(user, db)


@router.post("/taxonomy/reextract", tags=["settings"], status_code=202)
def reextract_all(user: Admin, db: DB):
    """Rerun traversal over cached trees with the active taxonomy."""
    ids = list(db.scalars(select(Document.id).where(Document.workspace_id == user.workspace_id, Document.status == "completed")))
    audit(db, user, "taxonomy.reextract", "taxonomy", None, documents=len(ids))
    for i in ids:
        enqueue(db, user.workspace_id, "reextract", i)
    db.commit()
    return {"queued": len(ids)}


@router.get("/users", tags=["settings"], response_model=list[UserOut])
def users(user: Viewer, db: DB):
    return db.scalars(select(User).where(User.workspace_id == user.workspace_id).order_by(User.name)).all()


@router.post("/users", tags=["settings"], response_model=UserOut, status_code=201)
def add_user(body: UserIn, user: Admin, db: DB):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "That email is already in use")
    u = User(workspace_id=user.workspace_id, email=body.email.lower(), name=body.name, role=body.role, password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    audit(db, user, "user.created", "user", u.id, role=u.role)
    db.commit()
    return u


@router.patch("/users/{user_id}", tags=["settings"], response_model=UserOut)
def edit_user(user_id: str, body: UserPatch, user: Admin, db: DB):
    u = owned(db, User, user_id, user)
    if u.id == user.id:
        raise HTTPException(422, "You cannot change your own role or access")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(u, k, v)
    audit(db, user, "user.updated", "user", u.id, **body.model_dump(exclude_none=True))
    db.commit()
    return u


@router.get("/audit", tags=["settings"])
def audit_log(user: Admin, db: DB, limit: int = Query(100, ge=1, le=500)):
    rows = db.execute(select(AuditEvent, User.name).outerjoin(User, User.id == AuditEvent.user_id).where(AuditEvent.workspace_id == user.workspace_id)
                      .order_by(AuditEvent.created_at.desc()).limit(limit))
    return [{"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "detail": a.detail, "user": n, "created_at": a.created_at} for a, n in rows]


@router.get("/feedback", tags=["settings"])
def feedback(user: Admin, db: DB):
    """Analyst corrections, exported for offline prompt and taxonomy work."""
    return [{"id": f.id, "signal_id": f.signal_id, "kind": f.kind, "payload": f.payload, "taxonomy_version": f.taxonomy_version, "prompt_version": f.prompt_version, "created_at": f.created_at}
            for f in db.scalars(select(AnalystFeedback).where(AnalystFeedback.workspace_id == user.workspace_id).order_by(AnalystFeedback.created_at.desc()).limit(500))]


@router.get("/jobs", tags=["settings"])
def jobs(user: Viewer, db: DB):
    return [{"id": j.id, "kind": j.kind, "status": j.status, "attempts": j.attempts, "error": j.error, "document_id": j.document_id, "created_at": j.created_at, "finished_at": j.finished_at}
            for j in db.scalars(select(ProcessingJob).where(ProcessingJob.workspace_id == user.workspace_id).order_by(ProcessingJob.created_at.desc()).limit(100))]
