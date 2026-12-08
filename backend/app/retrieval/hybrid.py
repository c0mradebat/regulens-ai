"""Free-form retrieval: dense (Qdrant) + BM25, reciprocal rank fusion, cross-encoder reranking.

Every query is filtered by workspace_id inside Qdrant and again when rows are loaded from SQL.
"""
import atexit
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from threading import RLock
from uuid import UUID

from qdrant_client import QdrantClient
from qdrant_client import models as qm
from rank_bm25 import BM25Okapi
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, DocumentChunk, DocumentNode

from .embeddings import embed, embedding_id, rerank

DEFAULTS = {"candidates": 24, "rrf_k": 60, "top_k": 6, "rerank": True, "min_relevance": -8.0}
_qlock = RLock()  # embedded Qdrant is not thread safe
_bm25: dict[str, tuple] = {}
STOP = set("the a an of to in for and or is are was were be by on at with which that this these what who how many much "
           "does do did has have had it its as from any show me find list".split())


@lru_cache
def qdrant() -> QdrantClient:
    s = get_settings()
    if s.qdrant_url:
        return QdrantClient(url=s.qdrant_url, timeout=30)
    if s.app_env == "test":
        return QdrantClient(":memory:")
    client = QdrantClient(path=str(s.storage_dir / "qdrant"))
    atexit.register(client.close)
    return client


def collection() -> str:
    # One collection per embedding model: vectors from different models are not comparable.
    return "chunks_" + re.sub(r"\W+", "_", embedding_id()).lower()


def ensure_collection(dim: int):
    with _qlock:
        if not qdrant().collection_exists(collection()):
            qdrant().create_collection(collection(), vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE))


def split(text: str, size: int = 700, overlap: int = 1) -> list[str]:
    from app.parsing.text import sentences

    units = [s for line in text.split("\n") for s in sentences(line)]
    out, cur = [], []
    for u in units:
        if cur and sum(map(len, cur)) + len(u) > size:
            out.append(" ".join(cur))
            cur = cur[-overlap:]
        cur.append(u)
    return out + ([" ".join(cur)] if cur else [])


def make_chunks(nodes: list[dict]) -> list[dict]:
    """Child chunks keep a pointer to their parent node, whose section path is embedded as context."""
    out = []
    for n in nodes:
        for page in sorted({s["page"] for s in n["segments"]}):
            for t in split("\n".join(s["text"] for s in n["segments"] if s["page"] == page)):
                out.append({"node_id": n["id"], "page": page, "text": t, "path": n["section_path"]})
    return out


def contextual(path: list[str], text: str) -> str:
    return f"{' > '.join(path)}\n{text}"


def delete_document(document_id: str):
    with _qlock:
        if qdrant().collection_exists(collection()):
            qdrant().delete(collection(), points_selector=qm.FilterSelector(filter=qm.Filter(
                must=[qm.FieldCondition(key="document_id", match=qm.MatchValue(value=document_id))])))


def index_chunks(workspace_id: str, document_id: str, rows: list[tuple[str, str]]):
    """rows: (chunk id, contextual text)"""
    delete_document(document_id)
    if not rows:
        return
    vecs = embed([t for _, t in rows])
    ensure_collection(len(vecs[0]))
    with _qlock:
        qdrant().upsert(collection(), points=[
            qm.PointStruct(id=str(UUID(cid)), vector=v, payload={"workspace_id": workspace_id, "document_id": document_id})
            for (cid, _), v in zip(rows, vecs)])


@dataclass
class Filters:
    document_ids: list[str] | None = None
    jurisdiction: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    origin: str | None = None


@dataclass
class Hit:
    chunk: DocumentChunk
    node: DocumentNode
    document: Document
    score: float
    ranks: dict = field(default_factory=dict)
    rerank: float | None = None


def allowed_documents(db: Session, ws: str, f: Filters) -> list[str]:
    q = select(Document.id).where(Document.workspace_id == ws)
    if f.document_ids:
        q = q.where(Document.id.in_(f.document_ids))
    if f.jurisdiction:
        q = q.where(Document.jurisdiction == f.jurisdiction)
    if f.origin:
        q = q.where(Document.origin == f.origin)
    if f.date_from:
        from datetime import date

        q = q.where(Document.publication_date >= date.fromisoformat(f.date_from))
    if f.date_to:
        from datetime import date

        q = q.where(Document.publication_date <= date.fromisoformat(f.date_to))
    return list(db.scalars(q))


def tokens(t: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9][a-z0-9.\-]*[a-z0-9]|[a-z0-9]", t.lower()):
        if w not in STOP:
            out.append(re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 5 and w.isalpha() else w)
    return out


def _dense(ws: str, query: str, docs: list[str], k: int) -> list[tuple[str, float]]:
    v = embed([query], query=True)[0]
    with _qlock:
        if not qdrant().collection_exists(collection()):
            return []
        r = qdrant().query_points(collection(), query=v, limit=k, query_filter=qm.Filter(must=[
            qm.FieldCondition(key="workspace_id", match=qm.MatchValue(value=ws)),
            qm.FieldCondition(key="document_id", match=qm.MatchAny(any=docs))]))
    return [(UUID(str(p.id)).hex, p.score) for p in r.points]


def _lexical(db: Session, ws: str, query: str, docs: list[str], k: int) -> list[tuple[str, float]]:
    stamp = tuple(db.execute(select(func.count(), func.max(DocumentChunk.created_at)).where(DocumentChunk.workspace_id == ws)).one())
    cached = _bm25.get(ws)
    if not cached or cached[0] != stamp:
        rows = db.execute(select(DocumentChunk.id, DocumentChunk.document_id, DocumentChunk.text, DocumentNode.section_path)
                          .join(DocumentNode, DocumentNode.id == DocumentChunk.node_id).where(DocumentChunk.workspace_id == ws)).all()
        corpus = [tokens(contextual(r[3], r[2])) for r in rows]
        cached = (stamp, [(r[0], r[1]) for r in rows], BM25Okapi(corpus) if corpus else None)
        _bm25[ws] = cached
    _, ids, bm = cached
    if not bm:
        return []
    ok = set(docs)
    scored = [(cid, float(s)) for (cid, did), s in zip(ids, bm.get_scores(tokens(query))) if did in ok and s > 0]
    return sorted(scored, key=lambda x: -x[1])[:k]


def search(db: Session, ws: str, query: str, mode: str = "hybrid", filters: Filters | None = None,
           config: dict | None = None) -> tuple[list[Hit], dict]:
    """mode: vector | hybrid. Returns hits and a retrieval trace."""
    cfg = {**DEFAULTS, **(config or {})}
    trace: dict = {"mode": mode, "embedding": embedding_id(), "config": cfg, "timings_ms": {}}
    t0 = time.perf_counter()

    def lap(name, t):
        trace["timings_ms"][name] = round((time.perf_counter() - t) * 1000, 1)

    docs = allowed_documents(db, ws, filters or Filters())
    trace["documents_in_scope"] = len(docs)
    if not docs:
        lap("total", t0)
        return [], trace
    t = time.perf_counter()
    dense = _dense(ws, query, docs, cfg["candidates"])
    lap("dense", t)
    lex: list = []
    if mode == "hybrid":
        t = time.perf_counter()
        lex = _lexical(db, ws, query, docs, cfg["candidates"])
        lap("bm25", t)
    ranks: dict[str, dict] = {}
    for i, (cid, s) in enumerate(dense):
        ranks.setdefault(cid, {}).update(dense_rank=i + 1, dense_score=round(s, 4))
    for i, (cid, s) in enumerate(lex):
        ranks.setdefault(cid, {}).update(bm25_rank=i + 1, bm25_score=round(s, 3))
    k = cfg["rrf_k"]
    fused = {c: sum(1 / (k + r[x]) for x in ("dense_rank", "bm25_rank") if x in r) for c, r in ranks.items()}
    order = (sorted(fused, key=lambda c: -fused[c]) if mode == "hybrid" else [c for c, _ in dense])[: cfg["candidates"]]
    rows = {c.id: (c, n, d) for c, n, d in db.execute(
        select(DocumentChunk, DocumentNode, Document).join(DocumentNode, DocumentNode.id == DocumentChunk.node_id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.id.in_(order), DocumentChunk.workspace_id == ws))}
    hits = [Hit(*rows[c], score=fused[c] if mode == "hybrid" else ranks[c]["dense_score"],
                ranks=ranks[c] | ({"rrf_rank": i + 1} if mode == "hybrid" else {})) for i, c in enumerate(order) if c in rows]
    if mode == "hybrid" and cfg["rerank"] and hits:
        t = time.perf_counter()
        pool = hits[:16]
        rr = rerank(query, [contextual([h.document.title, *h.node.section_path[1:]], h.chunk.text) for h in pool])
        if rr:
            for h, s in zip(pool, rr):
                h.rerank = h.score = round(s, 3)
            hits = sorted(pool, key=lambda h: -h.rerank)
            trace["reranker"] = get_settings().reranker_model
        lap("rerank", t)
    trace["counts"] = {"dense": len(dense), "bm25": len(lex), "fused": len(order)}
    lap("total", t0)
    return hits[: cfg["top_k"]], trace
