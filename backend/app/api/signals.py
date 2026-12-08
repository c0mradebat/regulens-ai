from datetime import date

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select

from app.models import AnalystFeedback, AuditEvent, Document, Review, RegulatorySignal, User, Workspace
from app.schemas import EvidenceOut, Page, ReviewIn, ReviewOut, SignalDetail, SignalOut, SignalPatch
from app.services import scoring, taxonomy
from app.services.audit import audit

from .deps import DB, Analyst, Viewer, owned
from .documents import out as document_out

router = APIRouter(prefix="/signals", tags=["signals"])
TRANSITIONS = {"approve": "approved", "reject": "rejected", "needs_evidence": "needs_evidence", "escalate": "escalated", "reopen": "pending"}


@router.get("", response_model=Page[SignalOut])
def list_signals(user: Viewer, db: DB, q: str = "", signal_type: str = "", jurisdiction: str = "", facility: str = "", impact: str = "",
                 min_confidence: float = 0, review_status: str = "", superseded: bool = False,
                 sort: str = Query("latest", pattern="^(latest|impact|confidence)$"), page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    S = RegulatorySignal
    stmt = select(S).where(S.workspace_id == user.workspace_id)
    if not superseded:
        stmt = stmt.where(S.superseded.is_(False))
    if q:
        stmt = stmt.where(or_(*[c.ilike(f"%{q}%") for c in (S.title, S.summary, S.facility_name, S.company_name, S.permit_number, S.product, S.agency)]))
    for col, v in ((S.signal_type, signal_type), (S.jurisdiction, jurisdiction), (S.facility_name, facility), (S.impact_band, impact), (S.review_status, review_status)):
        if v:
            stmt = stmt.where(col == v)
    if min_confidence:
        stmt = stmt.where(S.confidence >= min_confidence)
    order = {"latest": S.publication_date.desc().nulls_last(), "impact": S.impact_score.desc(), "confidence": S.confidence.desc()}[sort]
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    return Page(items=db.scalars(stmt.order_by(order, S.impact_score.desc(), S.id).offset((page - 1) * page_size).limit(page_size)).all(), total=total, page=page, page_size=page_size)


@router.get("/facets")
def facets(user: Viewer, db: DB):
    S = RegulatorySignal

    def vals(c):
        return sorted(v for v in db.scalars(select(c).where(S.workspace_id == user.workspace_id, S.superseded.is_(False)).distinct()) if v)
    labels = {c["id"]: c["label"] for c in taxonomy.active(db, user.workspace_id).content["categories"]}
    users = db.scalars(select(User).where(User.workspace_id == user.workspace_id, User.active)).all()
    return {"jurisdictions": vals(S.jurisdiction), "facilities": vals(S.facility_name), "categories": labels,
            "users": [{"id": u.id, "name": u.name, "role": u.role} for u in users]}


@router.get("/{signal_id}", response_model=SignalDetail)
def get_signal(signal_id: str, user: Viewer, db: DB):
    s = owned(db, RegulatorySignal, signal_id, user)
    people = {u.id: u.name for u in db.scalars(select(User).where(User.workspace_id == user.workspace_id))}
    labels = {c["id"]: c["label"] for c in taxonomy.active(db, user.workspace_id).content["categories"]}
    d = SignalDetail.model_validate(s, from_attributes=True)
    d.document = document_out(db, [db.get(Document, s.document_id)])[0]
    d.category_label, d.assignee = labels.get(s.signal_type, s.signal_type), people.get(s.assigned_to)
    d.reviews = [ReviewOut.model_validate(r).model_copy(update={"reviewer": people.get(r.reviewer_id)}) for r in
                 db.scalars(select(Review).where(Review.signal_id == s.id).order_by(Review.created_at.desc()))]
    return d


@router.get("/{signal_id}/evidence", response_model=list[EvidenceOut])
def evidence(signal_id: str, user: Viewer, db: DB):
    return owned(db, RegulatorySignal, signal_id, user).evidence


@router.get("/{signal_id}/audit")
def history(signal_id: str, user: Viewer, db: DB):
    owned(db, RegulatorySignal, signal_id, user)
    rows = db.execute(select(AuditEvent, User.name).outerjoin(User, User.id == AuditEvent.user_id).where(
        AuditEvent.entity_id == signal_id, AuditEvent.workspace_id == user.workspace_id).order_by(AuditEvent.created_at.desc()))
    return [{"id": a.id, "action": a.action, "detail": a.detail, "user": n, "created_at": a.created_at} for a, n in rows]


def _record(db, user, s, action, before, reason, changes):
    db.add(Review(signal_id=s.id, reviewer_id=user.id, action=action, from_status=before, to_status=s.review_status, reason=reason, changes=changes))
    audit(db, user, f"signal.{action}", "signal", s.id, reason=reason, changes=changes, from_status=before, to_status=s.review_status)
    if action in ("edit", "reject", "needs_evidence", "approve"):
        db.add(AnalystFeedback(workspace_id=s.workspace_id, signal_id=s.id, user_id=user.id, kind=action, payload={"reason": reason, "changes": changes,
               "original": s.original_output}, taxonomy_version=s.taxonomy_version, prompt_version=s.prompt_version))


@router.post("/{signal_id}/review", response_model=SignalDetail)
def review(signal_id: str, body: ReviewIn, user: Analyst, db: DB):
    s = owned(db, RegulatorySignal, signal_id, user)
    before, changes = s.review_status, {}
    if body.action in ("reject", "needs_evidence", "escalate", "comment") and not body.reason.strip():
        raise HTTPException(422, "Give a reason for this action")
    if body.action == "assign":
        target = db.get(User, body.assign_to) if body.assign_to else None
        if not target or target.workspace_id != user.workspace_id:
            raise HTTPException(422, "Choose a reviewer in this workspace")
        prev = db.get(User, s.assigned_to) if s.assigned_to else None
        changes = {"assigned_to": {"from": prev.name if prev else None, "to": target.name}}
        s.assigned_to = target.id
    elif body.action in TRANSITIONS:
        s.review_status = TRANSITIONS[body.action]
        if s.review_status == before:
            raise HTTPException(409, f"This signal is already {before.replace('_', ' ')}")
    _record(db, user, s, body.action, before, body.reason, changes)
    db.commit()
    return get_signal(signal_id, user, db)


@router.patch("/{signal_id}", response_model=SignalDetail)
def edit(signal_id: str, body: SignalPatch, user: Analyst, db: DB):
    """Correct fields. The extractor's output stays in original_output."""
    s = owned(db, RegulatorySignal, signal_id, user)
    data = body.model_dump(exclude_unset=True, exclude={"reason"})
    for f in ("signal_type", "title", "summary", "impact_score"):
        if f in data and data[f] is None:
            raise HTTPException(422, f"{f} cannot be empty")
    if "signal_type" in data and data["signal_type"] not in {c["id"] for c in taxonomy.active(db, user.workspace_id).content["categories"]}:
        raise HTTPException(422, "Unknown signal category")
    changes = {}
    for k, v in data.items():
        old = getattr(s, k)
        if old != v:
            changes[k] = {"from": old.isoformat() if isinstance(old, date) else old, "to": v.isoformat() if isinstance(v, date) else v}
            setattr(s, k, v)
    if not changes:
        raise HTTPException(422, "Nothing was changed")
    if "impact_score" in changes:
        cfg = {**scoring.DEFAULTS, **((db.get(Workspace, user.workspace_id).settings or {}).get("scoring") or {})}
        s.impact_band = scoring.band(s.impact_score, cfg)
    _record(db, user, s, "edit", s.review_status, body.reason, changes)
    db.commit()
    return get_signal(signal_id, user, db)
