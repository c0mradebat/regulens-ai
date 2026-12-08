import os
import tempfile
from pathlib import Path

# Configure before the app is imported. TEST_DATABASE_URL runs the suite on Postgres.
_tmp = tempfile.mkdtemp(prefix="regulens-test-")
for k in ("REDIS_URL", "QDRANT_URL", "NEO4J_URI", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
    os.environ[k] = ""
os.environ.update(APP_ENV="test", STORAGE_DIR=_tmp, DATABASE_URL=os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/t.db", PARSER="pymupdf",
                  EMBEDDING_PROVIDER="hash", RERANKER="none", RATE_LIMIT_PER_MINUTE="100000", SECRET_KEY="t" * 40, DEMO_MODE="true")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Organization, User, Workspace  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "sample_documents"
_pw = hash_password("correct-horse")


@pytest.fixture(scope="session", autouse=True)
def schema():
    from alembic import command
    from alembic.config import Config

    Base.metadata.drop_all(engine)
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def tenant(db):
    """Factory for isolated tenants with one user per role."""
    from uuid import uuid4

    def make():
        tag = uuid4().hex[:8]
        org = Organization(name=f"Org {tag}")
        db.add(org)
        db.flush()
        ws = Workspace(organization_id=org.id, name=f"WS {tag}", settings={})
        db.add(ws)
        db.flush()
        out = {"ws": ws.id}
        for role in ("admin", "analyst", "viewer"):
            u = User(workspace_id=ws.id, email=f"{role}-{tag}@test.example", name=role.title(), role=role, password_hash=_pw)
            db.add(u)
            db.flush()
            out[role] = TestClient(app, headers={"Authorization": f"Bearer {create_token(u)}"}, raise_server_exceptions=False)
            out[f"{role}_user"] = u
        db.commit()
        return out
    return make


@pytest.fixture
def t(tenant):
    return tenant()


def upload(tn, name="port-linden-air-permit-amendment-2026.pdf", process=True) -> str:
    """Upload through the API and run the queued job, as a worker would."""
    from sqlalchemy import select

    from app.models import ProcessingJob
    from app.workers.queue import run_job

    r = tn["analyst"].post("/api/v1/documents/upload", files=[("files", (name, (SAMPLES / name).read_bytes()))])
    assert r.status_code == 202, r.text
    did = r.json()[0]["document"]["id"]
    if process:
        with SessionLocal() as s:
            jid = s.scalar(select(ProcessingJob.id).where(ProcessingJob.document_id == did))
        assert run_job(jid) == "completed"
    return did
