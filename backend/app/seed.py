"""Seed the demonstration workspace:  python -m app.seed

Idempotent. Files are processed by the real pipeline; no signal, score or metric is hand-written."""
import json
import os
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.core.security import hash_password
from app.ingestion.connectors import ensure_sources
from app.ingestion.service import ingest
from app.models import Document, EvaluationDataset, Organization, User, Workspace
from app.services import taxonomy
from app.services.pipeline import process_document

ORG = "Demonstration Organization"


def seed(process: bool = True) -> str:
    s = get_settings()
    pw = os.environ.get("DEMO_PASSWORD") or os.urandom(18).hex()  # demo sign-in needs no password
    with session_scope() as db:
        org = db.scalar(select(Organization).where(Organization.name == ORG))
        if not org:
            org = Organization(name=ORG)
            db.add(org)
            db.flush()
            db.add(Workspace(organization_id=org.id, name="Industrial Permits (Demo)", settings={}))
            db.flush()
        ws = db.scalar(select(Workspace).where(Workspace.organization_id == org.id)).id
        for role, name in (("admin", "Demo Admin"), ("analyst", "Demo Analyst"), ("viewer", "Demo Viewer")):
            email = f"{role}@demo.regulens.example"
            if not db.scalar(select(User).where(User.email == email)):
                db.add(User(workspace_id=ws, email=email, name=name, role=role, password_hash=hash_password(pw)))
        ensure_sources(db, ws)
    with session_scope() as db:
        taxonomy.active(db, ws)
        d = json.loads((s.data_dir / "evaluation_datasets" / "demo.json").read_text())
        row = db.scalar(select(EvaluationDataset).where(EvaluationDataset.workspace_id == ws, EvaluationDataset.name == d["name"]))
        if row:
            row.items, row.description = d["items"], d["description"]
        else:
            db.add(EvaluationDataset(workspace_id=ws, **d))
    ids = []
    for f in sorted((s.data_dir / "sample_documents").iterdir()):
        if f.name.startswith("."):
            continue
        with session_scope() as db:
            r = ingest(db, ws, f.name, f.read_bytes(), origin="synthetic", source_identifier="demo-corpus")
            if r.duplicate:
                r.document.duplicate_uploads -= 1  # re-seeding is not a user upload
            if r.document.status != "completed":
                ids.append((r.document.id, f.name))
    for i, name in ids if process else []:
        print("Processing", name, flush=True)
        process_document(i)
    with session_scope() as db:
        n = len(list(db.scalars(select(Document.id).where(Document.workspace_id == ws))))
    print(f"Demo workspace ready: {n} documents")
    return ws


if __name__ == "__main__":
    seed("--no-process" not in sys.argv)
