"""Overview, research, graph, retrieval lab, traces and global search."""
import time
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select

from app.agents import research
from app.core.db import utcnow
from app.graph import store
from app.models import Conversation, DataSource, Document, ExecutionTrace, GraphEntity, GraphRelation, Message, RegulatorySignal, TraceStage, Workspace
from app.retrieval import hybrid, vectorless
from app.schemas import ResearchIn, RetrievalIn, SignalOut
from app.services import taxonomy
from app.services.pipeline import load_nodes

from .deps import DB, Analyst, Viewer, owned

router = APIRouter()


# ------------------------------------------------------------------ overview
@router.get("/overview", tags=["overview"])
def overview(user: Viewer, db: DB):
    ws, S, D = user.workspace_id, RegulatorySignal, Document
    sigs = db.scalars(select(S).where(S.workspace_id == ws, S.superseded.is_(False), S.review_status != "rejected")).all()
    docs = db.scalars(select(D).where(D.workspace_id == ws)).all()
    labels = {c["id"]: c["label"] for c in taxonomy.active(db, ws).content["categories"]}
    today = utcnow().date()
    months, y, m = [], today.year, today.month
    for _ in range(12):
        months.append(f"{y}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    by_month = Counter(s.publication_date.strftime("%Y-%m") for s in sigs if s.publication_date)
    fac: dict[str, list] = {}
    for s in sigs:
        if s.facility_name:
            fac.setdefault(s.facility_name, []).append(s.impact_score)
    recent = sorted(sigs, key=lambda s: (s.publication_date or today.min, s.impact_score), reverse=True)
    week = utcnow() - timedelta(days=7)
    sources = db.scalars(select(DataSource).where(DataSource.workspace_id == ws)).all()
    synced = [s.last_synced_at for s in sources if s.last_synced_at]
    return {"kpis": {"documents": len(docs), "documents_failed": sum(d.status == "failed" for d in docs), "new_signals": sum(s.created_at >= week for s in sigs),
                     "signals": len(sigs), "high_impact": sum(s.impact_band in ("high", "critical") for s in sigs),
                     "high_impact_provisional": sum(s.impact_band in ("high", "critical") and s.impact_provisional for s in sigs),
                     "pending": sum(s.review_status == "pending" for s in sigs)},
            "activity": [{"month": k, "signals": by_month.get(k, 0)} for k in reversed(months)],
            "categories": [{"id": k, "label": labels.get(k, k), "count": n} for k, n in Counter(s.signal_type for s in sigs).most_common()],
            "impact": [{"band": b, "count": sum(s.impact_band == b for s in sigs)} for b in ("critical", "high", "medium", "low")],
            "facilities": sorted(({"name": k, "count": len(v), "max_impact": max(v)} for k, v in fac.items()), key=lambda x: (-x["count"], -x["max_impact"]))[:6],
            "regions": [{"name": k, "count": n} for k, n in Counter(s.jurisdiction or "Unspecified" for s in sigs).most_common(8)],
            "recent_documents": [{"id": d.id, "title": d.title, "status": d.status, "origin": d.origin, "created_at": d.created_at} for d in sorted(docs, key=lambda d: d.created_at, reverse=True)[:6]],
            "recent_signals": [SignalOut.model_validate(s) for s in recent[:10]], "category_labels": labels,
            "origins": Counter(d.origin for d in docs), "last_sync": max(synced) if synced else None}


@router.get("/search", tags=["overview"])
def global_search(user: Viewer, db: DB, q: str = Query(min_length=2, max_length=100)):
    like, ws = f"%{q}%", user.workspace_id
    S, D = RegulatorySignal, Document
    sig = db.scalars(select(S).where(S.workspace_id == ws, S.superseded.is_(False), or_(S.title.ilike(like), S.facility_name.ilike(like), S.permit_number.ilike(like))).limit(6))
    doc = db.scalars(select(D).where(D.workspace_id == ws, or_(D.title.ilike(like), D.facility_name.ilike(like), D.permit_number.ilike(like), D.agency.ilike(like))).limit(6))
    ent = db.scalars(select(GraphEntity).where(GraphEntity.workspace_id == ws, GraphEntity.name.ilike(like), GraphEntity.label.not_in(["RegulatorySignal", "ComplianceEvent"])).limit(6))
    return {"signals": [{"id": s.id, "title": s.title, "sub": s.facility_name} for s in sig], "documents": [{"id": d.id, "title": d.title, "sub": d.agency} for d in doc],
            "entities": [{"id": e.id, "title": e.name, "sub": e.label} for e in ent]}


@router.get("/notifications", tags=["overview"])
def notifications(user: Viewer, db: DB):
    ws, S = user.workspace_id, RegulatorySignal
    out = [{"kind": "assigned", "title": s.title, "detail": "Assigned to you", "href": f"/signals/{s.id}", "at": s.updated_at}
           for s in db.scalars(select(S).where(S.workspace_id == ws, S.assigned_to == user.id, S.review_status.in_(["pending", "escalated", "needs_evidence"]), S.superseded.is_(False)).limit(8))]
    out += [{"kind": "escalated", "title": s.title, "detail": "Escalated", "href": f"/signals/{s.id}", "at": s.updated_at}
            for s in db.scalars(select(S).where(S.workspace_id == ws, S.review_status == "escalated", S.superseded.is_(False)).limit(8)) if s.assigned_to != user.id]
    out += [{"kind": "failed", "title": d.title, "detail": d.error or "Processing failed", "href": f"/documents/{d.id}", "at": d.updated_at}
            for d in db.scalars(select(Document).where(Document.workspace_id == ws, Document.status == "failed").limit(8))]
    out += [{"kind": "high_impact", "title": s.title, "detail": f"{s.impact_band.title()} impact, pending review", "href": f"/signals/{s.id}", "at": s.created_at}
            for s in db.scalars(select(S).where(S.workspace_id == ws, S.impact_band.in_(["critical", "high"]), S.review_status == "pending", S.superseded.is_(False)).order_by(S.impact_score.desc()).limit(6))]
    return out[:15]


# ------------------------------------------------------------------ research
@router.post("/research/query", tags=["research"])
def ask(body: ResearchIn, user: Analyst, db: DB):
    if body.conversation_id:
        conv = owned(db, Conversation, body.conversation_id, user)
        if conv.user_id != user.id:
            raise HTTPException(404, "Conversation not found")
    else:
        conv = Conversation(workspace_id=user.workspace_id, user_id=user.id, title=body.question[:120])
        db.add(conv)
        db.commit()
    f = hybrid.Filters(body.document_ids, body.jurisdiction, body.date_from.isoformat() if body.date_from else None, body.date_to.isoformat() if body.date_to else None)
    ans = research.run(db, user.workspace_id, body.question, f)
    db.add(Message(conversation_id=conv.id, role="user", content=body.question, payload={}))
    db.flush()
    m = Message(conversation_id=conv.id, role="assistant", content=ans["answer"], payload=ans)
    db.add(m)
    conv.updated_at = utcnow()
    db.commit()
    return {"conversation_id": conv.id, "message_id": m.id, **ans}


@router.get("/research/conversations", tags=["research"])
def conversations(user: Viewer, db: DB):
    rows = db.scalars(select(Conversation).where(Conversation.workspace_id == user.workspace_id, Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(50))
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]


def _conv(db, user, cid):
    c = owned(db, Conversation, cid, user)
    if c.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return c


@router.get("/research/conversations/{conversation_id}", tags=["research"])
def conversation(conversation_id: str, user: Viewer, db: DB):
    c = _conv(db, user, conversation_id)
    ms = db.scalars(select(Message).where(Message.conversation_id == c.id).order_by(Message.created_at))
    return {"id": c.id, "title": c.title, "messages": [{"id": m.id, "role": m.role, "content": m.content, "payload": m.payload, "created_at": m.created_at} for m in ms]}


@router.delete("/research/conversations/{conversation_id}", tags=["research"], status_code=204)
def delete_conversation(conversation_id: str, user: Analyst, db: DB):
    db.delete(_conv(db, user, conversation_id))
    db.commit()


# ------------------------------------------------------------------ graph
@router.get("/graph/search", tags=["graph"])
def graph_search(user: Viewer, db: DB, q: str = "", labels: list[str] = Query(default=[]), limit: int = Query(200, ge=1, le=500)):
    return store.search(db, user.workspace_id, q, labels, limit)


@router.get("/graph/entity/{entity_id}", tags=["graph"])
def graph_entity(entity_id: str, user: Viewer, db: DB):
    e = owned(db, GraphEntity, entity_id, user)
    rels = []
    for r in db.scalars(select(GraphRelation).where(or_(GraphRelation.source_id == e.id, GraphRelation.target_id == e.id))):
        outgoing = r.source_id == e.id
        o = db.get(GraphEntity, r.target_id if outgoing else r.source_id)
        rels.append({"id": r.id, "type": r.type, "outgoing": outgoing, "other": {"id": o.id, "name": o.name, "label": o.label}, "evidence": r.evidence})
    return {"id": e.id, "label": e.label, "name": e.name, "props": e.props, "relations": rels}


@router.get("/graph/neighbors/{entity_id}", tags=["graph"])
def graph_neighbors(entity_id: str, user: Viewer, db: DB, depth: int = Query(1, ge=1, le=3), types: list[str] = Query(default=[])):
    owned(db, GraphEntity, entity_id, user)
    return store.neighbors(db, user.workspace_id, entity_id, depth, types)


# ------------------------------------------------------------------ retrieval lab
@router.post("/retrieval/compare", tags=["retrieval"])
def compare(body: RetrievalIn, user: Viewer, db: DB):
    ws = user.workspace_id
    if body.document_id:
        owned(db, Document, body.document_id, user)
    content = taxonomy.active(db, ws).content
    cfg = db.get(Workspace, ws).settings or {}
    cats = {c["id"]: c for c in content["categories"]}
    f = hybrid.Filters([body.document_id] if body.document_id else None)
    res = {}
    for mode in ("vector", "hybrid"):
        hits, tr = hybrid.search(db, ws, body.query, mode, f, {**(cfg.get("hybrid") or {}), "top_k": body.top_k})
        res[mode] = {"latency_ms": tr["timings_ms"]["total"], "trace": tr, "results": [
            {"document_id": h.document.id, "document_title": h.document.title, "node_id": h.node.id, "heading": h.node.heading, "section_path": h.node.section_path,
             "page": h.chunk.page, "score": h.score, "text": h.chunk.text, "ranks": h.ranks, "rerank": h.rerank,
             "explanation": (f"Cosine similarity {h.score:.3f}" if mode == "vector" else
                             f"Dense rank {h.ranks.get('dense_rank', '–')}, BM25 rank {h.ranks.get('bm25_rank', '–')}" + (f", reranked {h.rerank:+.2f}" if h.rerank is not None else ""))} for h in hits]}
    routed = [body.category] if body.category in cats else vectorless.categories_for_question(body.query, content)
    t = time.perf_counter()
    found = []
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.id.in_(hybrid.allowed_documents(db, ws, f))))}
    for did, d in docs.items():
        nodes = {n["id"]: n for n in load_nodes(db, did)} if routed else {}
        for cid in routed:
            for m in vectorless.retrieve(list(nodes.values()), cats[cid], cfg.get("vectorless")):
                found.append({"document_id": did, "document_title": d.title, "node_id": m.node_id, "heading": m.heading, "section_path": m.section_path,
                              "page": (nodes[m.node_id]["segments"] or [{"page": m.page_start}])[0]["page"], "score": m.score, "text": nodes[m.node_id]["text"][:700], "category": cid,
                              "vocabulary": m.vocabulary, "breakdown": m.breakdown, "explanation": m.explanation})
    found.sort(key=lambda x: -x["score"])
    ms = round((time.perf_counter() - t) * 1000, 1)
    res["vectorless"] = {"latency_ms": ms, "results": found[: body.top_k], "trace": {"mode": "vectorless", "engine": vectorless.ENGINE_VERSION, "categories": routed,
                         "routing": "selected" if body.category in cats else "taxonomy vocabulary", "nodes_matched": len(found), "timings_ms": {"total": ms},
                         "config": {**vectorless.DEFAULTS, **(cfg.get("vectorless") or {})}, "miss": not found,
                         "miss_reason": None if found else ("No taxonomy category matches this question" if not routed else "No section matched the category vocabulary")}}
    return res


# ------------------------------------------------------------------ traces
def _trace(t):
    return {k: getattr(t, k) for k in ("id", "kind", "name", "status", "duration_ms", "tokens_in", "tokens_out", "cost_usd", "error", "document_id", "created_at")}


@router.get("/traces", tags=["traces"])
def traces(user: Viewer, db: DB, kind: str = "", status: str = "", page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    q = select(ExecutionTrace).where(ExecutionTrace.workspace_id == user.workspace_id)
    if kind:
        q = q.where(ExecutionTrace.kind == kind)
    if status:
        q = q.where(ExecutionTrace.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(ExecutionTrace.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_trace(t) for t in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/traces/{trace_id}", tags=["traces"])
@router.get("/research/traces/{trace_id}", tags=["research"])
def trace(trace_id: str, user: Viewer, db: DB):
    t = owned(db, ExecutionTrace, trace_id, user)
    st = db.scalars(select(TraceStage).where(TraceStage.trace_id == t.id).order_by(TraceStage.position))
    return {**_trace(t), "stages": [{k: getattr(s, k) for k in ("id", "stage", "status", "started_at", "ended_at", "duration_ms", "provider", "tokens_in", "tokens_out",
                                                               "cost_usd", "inputs", "outputs", "error")} for s in st]}
