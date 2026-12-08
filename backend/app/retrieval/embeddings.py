"""Configurable embedding and reranking providers."""
import hashlib
import math
import re
from functools import lru_cache
from threading import Lock

from app.core.config import get_settings

_lock = Lock()


@lru_cache
def _fastembed():
    from fastembed import TextEmbedding

    return TextEmbedding(get_settings().embedding_model, cache_dir=str(get_settings().storage_dir / "models"))


@lru_cache
def _cross_encoder():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(get_settings().reranker_model, cache_dir=str(get_settings().storage_dir / "models"))


def _hash_vec(t: str, dim: int = 256) -> list[float]:
    """Feature hashing. A dependency-free stand-in for tests, not a semantic model."""
    v = [0.0] * dim
    for w in re.findall(r"\w+", t.lower()):
        v[int(hashlib.md5(w[:6].encode()).hexdigest(), 16) % dim] += 1
    n = math.sqrt(sum(x * x for x in v)) or 1
    return [x / n for x in v]


def embed(texts: list[str], query: bool = False) -> list[list[float]]:
    s = get_settings()
    if s.embedding_provider == "hash":
        return [_hash_vec(t) for t in texts]
    if s.embedding_provider == "openai":
        from app.services.llm import _client

        out = []
        for i in range(0, len(texts), 96):
            r = _client().embeddings.create(model=s.embedding_model, input=texts[i:i + 96])
            out += [d.embedding for d in r.data]
        return out
    with _lock:
        m = _fastembed()
        return [v.tolist() for v in (m.query_embed(texts) if query else m.embed(texts, batch_size=16))]


def rerank(query: str, texts: list[str]) -> list[float] | None:
    if get_settings().reranker != "fastembed" or not texts:
        return None
    with _lock:
        return [float(x) for x in _cross_encoder().rerank(query, texts)]


def embedding_id() -> str:
    s = get_settings()
    return "hash-256" if s.embedding_provider == "hash" else f"{s.embedding_provider}:{s.embedding_model}"
