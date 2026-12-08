"""Deterministic semantic-tree retrieval for known signal categories.

No embeddings and no query-time LLM call: cached nodes are scored against a versioned vocabulary using
the transparent additive rules in WEIGHTS. The same tree + taxonomy + config always gives the same result.
"""
import re
from dataclasses import dataclass, field
from functools import lru_cache

ENGINE_VERSION = "vectorless-1.0"
DEFAULTS = {
    "weights": {"term": 3.0, "synonym": 2.0, "related": 1.0},
    "fields": {"heading": 2.0, "summary": 0.5, "text": 1.0},
    "section_bonus": 1.5,
    "parent_bonus": 1.0,
    "child_bonus": 0.5,
    "min_score": 3.0,
    "top_k": 6,
    "max_chars": 12_000,
}


@lru_cache(maxsize=4096)
def phrase_regex(phrase: str) -> re.Pattern:
    words = []
    for w in phrase.strip().split():
        words.append(re.escape(w[:-1]) + r"\w*" if w.endswith("*") else re.escape(w))
    body = r"[\s\-]+".join(words)
    # Plain words also match their plural.
    return re.compile(rf"(?<!\w){body}{'' if phrase.endswith('*') else '(?:s|es)?'}(?!\w)", re.I)


@dataclass
class Match:
    node_id: str
    heading: str
    section_path: list[str]
    page_start: int
    page_end: int
    score: float
    vocabulary: list[dict] = field(default_factory=list)
    breakdown: list[dict] = field(default_factory=list)
    explanation: str = ""


def vocabulary(cat: dict) -> list[tuple[str, str]]:
    return ([(p, "term") for p in cat.get("terms", [])] + [(p, "synonym") for p in cat.get("synonyms", [])]
            + [(p, "related") for p in cat.get("related_terms", []) + cat.get("retrieval_keywords", [])])


def retrieve(nodes: list[dict], cat: dict, config: dict | None = None) -> list[Match]:
    cfg = {**DEFAULTS, **(config or {})}
    vocab = list(dict.fromkeys(vocabulary(cat)))
    by_id = {n["id"]: n for n in nodes}

    def heading_hit(n) -> bool:
        return bool(n) and any(k != "related" and phrase_regex(p).search(n["heading"]) for p, k in vocab)

    out: list[Match] = []
    seen: set[str] = set()
    for n in nodes:
        found, parts, core = [], [], False
        for phrase, kind in vocab:
            rx = phrase_regex(phrase)
            where = [f for f in ("heading", "summary", "text") if rx.search(n[f] or "")]
            # Text restates the summary; count the stronger of the two.
            if "text" in where and "summary" in where:
                where.remove("summary")
            if not where:
                continue
            pts = cfg["weights"][kind] * sum(cfg["fields"][f] for f in where)
            found.append({"phrase": phrase, "kind": kind, "fields": where})
            parts.append({"rule": f"{kind} “{phrase}” in {' + '.join(where)}", "points": round(pts, 2)})
            core = core or kind != "related"
        if not core:
            continue
        if n["node_type"] in cat.get("sections", []):
            parts.append({"rule": f"section type is {n['node_type']}", "points": cfg["section_bonus"]})
        if heading_hit(by_id.get(n["parent_id"])):
            parts.append({"rule": "parent heading matches", "points": cfg["parent_bonus"]})
        if any(heading_hit(by_id.get(c)) for c in n["child_ids"]):
            parts.append({"rule": "child heading matches", "points": cfg["child_bonus"]})
        score = sum(p["points"] for p in parts)
        # A heading with no body carries no evidence of its own.
        fp = re.sub(r"\W+", "", n["text"].lower())
        if score < cfg["min_score"] or not fp or fp in seen:
            continue
        seen.add(fp)
        parts.sort(key=lambda p: -p["points"])
        out.append(Match(n["id"], n["heading"], n["section_path"], n["page_start"], n["page_end"], round(score, 2), found,
                         parts, "Matched because: " + "; ".join(p["rule"] for p in parts[:3])))
    out.sort(key=lambda m: (-m.score, by_id[m.node_id]["position"]))
    bounded, chars = [], 0
    for m in out[: cfg["top_k"]]:
        chars += len(by_id[m.node_id]["text"])
        if bounded and chars > cfg["max_chars"]:
            break
        bounded.append(m)
    return bounded


def categories_for_question(question: str, taxonomy: dict) -> list[str]:
    """Route a question to categories using the taxonomy's own vocabulary."""
    scores = {}
    q = question.lower()
    for c in taxonomy["categories"]:
        s = sum({"term": 3, "synonym": 2, "related": 0.5}[k] for p, k in vocabulary(c) if phrase_regex(p).search(q))
        label = [w[:5] for w in re.findall(r"[a-z]{3,}", c["label"].lower())]
        hits = sum(1 for w in label if re.search(rf"\b{w}", q))
        if label and hits == len(label):
            s += 4
        if s >= 2:
            scores[c["id"]] = s
    top = max(scores.values(), default=0)
    return [k for k, v in sorted(scores.items(), key=lambda kv: -kv[1]) if v >= top * 0.5][:4]
