"""Entity resolution: normalized exact match, then conservative fuzzy match."""
import re
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

SUFFIX = re.compile(r"\b(incorporated|inc|llc|l\.l\.c|corporation|corp|company|co|ltd|limited|lp|plc|the)\b\.?", re.I)


def normalize(name: str) -> str:
    s = re.sub(r"[^\w\s]", " ", SUFFIX.sub(" ", name.lower().replace("&", " and ")))
    return re.sub(r"\s+", " ", s).strip() or name.lower().strip()


def same(a: str, b: str, threshold: float = 0.92) -> bool:
    if a == b:
        return True
    # "Plant 2" and "Plant 3" are similar strings but different plants.
    if re.findall(r"\d+|\b[a-z]\b", a) != re.findall(r"\d+|\b[a-z]\b", b):
        return False
    return SequenceMatcher(None, a, b).ratio() >= threshold


def resolve(db: Session, model, workspace_id: str, name: str | None, **defaults):
    if not name:
        return None
    norm = normalize(name)
    rows = db.scalars(select(model).where(model.workspace_id == workspace_id)).all()
    row = next((r for r in rows if r.normalized == norm), None) or next((r for r in rows if same(r.normalized, norm)), None)
    if row is None:
        row = model(workspace_id=workspace_id, name=name.strip(), normalized=norm, aliases=[], **defaults)
        db.add(row)
        db.flush()
        return row
    if name != row.name and name not in row.aliases:
        row.aliases = [*row.aliases, name]
    for k, v in defaults.items():
        if getattr(row, k) is None and v is not None:
            setattr(row, k, v)
    return row
