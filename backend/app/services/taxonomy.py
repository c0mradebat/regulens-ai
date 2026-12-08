import re

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import SignalTaxonomy, TaxonomyVersion


class TaxonomyError(ValueError):
    pass


def default_content() -> dict:
    return yaml.safe_load((get_settings().data_dir / "taxonomy" / "default.yaml").read_text())


def validate_content(content: dict) -> None:
    cats = content.get("categories")
    if not isinstance(cats, list) or not cats:
        raise TaxonomyError("The taxonomy needs at least one category")
    seen = set()
    for c in cats:
        cid = c.get("id") if isinstance(c, dict) else None
        if not cid or not re.fullmatch(r"[A-Z][A-Z_]{2,48}", cid):
            raise TaxonomyError(f"Invalid category id: {cid!r}")
        if cid in seen:
            raise TaxonomyError(f"Duplicate category id: {cid}")
        seen.add(cid)
        if not c.get("label") or not c.get("description"):
            raise TaxonomyError(f"{cid}: label and description are required")
        for k in ("terms", "synonyms", "related_terms", "retrieval_keywords", "sections", "fields"):
            v = c.get(k, [])
            if not isinstance(v, list) or any(not isinstance(x, str) or not x.strip() for x in v):
                raise TaxonomyError(f"{cid}: {k} must be a list of non-empty strings")
        ex = c.get("extraction") or {}
        if ex.get("mode") == "value_change" and (not ex.get("subject") or ex.get("direction") not in ("increase", "decrease", "any")):
            raise TaxonomyError(f"{cid}: value_change needs a subject and a direction")
        for rx in [*ex.get("triggers", []), *ex.get("exclude", []), ex.get("subject") or ""]:
            try:
                re.compile(rx)
            except re.error as e:
                raise TaxonomyError(f"{cid}: invalid pattern {rx!r}: {e}") from None


def active(db: Session, ws: str) -> TaxonomyVersion:
    t = db.scalar(select(SignalTaxonomy).where(SignalTaxonomy.workspace_id == ws))
    if not t:
        t = SignalTaxonomy(workspace_id=ws, name="Environmental regulatory signals")
        db.add(t)
        db.flush()
        v = TaxonomyVersion(taxonomy_id=t.id, version=1, content=default_content(), note="Initial taxonomy")
        db.add(v)
        db.flush()
        t.active_version_id = v.id
        db.commit()
    return db.get(TaxonomyVersion, t.active_version_id)


def versions(db: Session, ws: str) -> list[TaxonomyVersion]:
    cur = active(db, ws)
    return list(db.scalars(select(TaxonomyVersion).where(TaxonomyVersion.taxonomy_id == cur.taxonomy_id)
                           .order_by(TaxonomyVersion.version.desc())))


def save(db: Session, ws: str, content: dict, note: str, user_id: str) -> TaxonomyVersion:
    validate_content(content)
    cur = active(db, ws)
    n = db.scalar(select(func.max(TaxonomyVersion.version)).where(TaxonomyVersion.taxonomy_id == cur.taxonomy_id)) + 1
    v = TaxonomyVersion(taxonomy_id=cur.taxonomy_id, version=n, content=content, note=note, created_by=user_id)
    db.add(v)
    db.flush()
    db.get(SignalTaxonomy, cur.taxonomy_id).active_version_id = v.id
    return v
