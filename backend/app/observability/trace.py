"""Execution traces. Stages are committed as they finish so a crashed run stays inspectable."""
import logging
import time
from contextlib import contextmanager

from sqlalchemy import func, select

from app.core.db import session_scope, utcnow
from app.models import ExecutionTrace, TraceStage

log = logging.getLogger("regulens")


class StageHandle:
    def __init__(self):
        self.inputs: dict = {}
        self.outputs: dict = {}
        self.provider: str | None = None
        self.tokens_in = self.tokens_out = 0
        self.cost = 0.0
        self.status = "ok"  # ok | warning | skipped | failed

    def usage(self, u):
        if u:
            self.tokens_in += u.tokens_in
            self.tokens_out += u.tokens_out
            self.cost += u.cost
            self.provider = u.model


class Tracer:
    def __init__(self, workspace_id: str, kind: str, name: str, document_id: str | None = None):
        self.t0 = time.perf_counter()
        with session_scope() as s:
            t = ExecutionTrace(workspace_id=workspace_id, kind=kind, name=name[:500], document_id=document_id)
            s.add(t)
            s.flush()
            self.id = t.id

    @contextmanager
    def stage(self, name: str, **inputs):
        h = StageHandle()
        h.inputs = inputs
        started, t0, err = utcnow(), time.perf_counter(), None
        try:
            yield h
        except Exception as e:
            h.status, err = "failed", f"{type(e).__name__}: {e}"[:2000]
            raise
        finally:
            with session_scope() as s:
                pos = s.scalar(select(func.count()).select_from(TraceStage).where(TraceStage.trace_id == self.id))
                s.add(
                    TraceStage(
                        trace_id=self.id, position=pos, stage=name, status=h.status, started_at=started,
                        ended_at=utcnow(), duration_ms=(time.perf_counter() - t0) * 1000, provider=h.provider,
                        tokens_in=h.tokens_in, tokens_out=h.tokens_out, cost_usd=h.cost,
                        inputs=h.inputs, outputs=h.outputs, error=err,
                    )
                )

    def finish(self, status: str = "ok", error: str | None = None):
        with session_scope() as s:
            t = s.get(ExecutionTrace, self.id)
            stages = s.scalars(select(TraceStage).where(TraceStage.trace_id == self.id)).all()
            if status == "ok" and any(x.status in ("warning", "failed") for x in stages):
                status = "warning"
            t.status, t.error = status, error
            t.duration_ms = (time.perf_counter() - self.t0) * 1000
            t.tokens_in = sum(x.tokens_in for x in stages)
            t.tokens_out = sum(x.tokens_out for x in stages)
            t.cost_usd = sum(x.cost_usd for x in stages)
