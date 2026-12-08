"""Evaluation harness. Every number comes from running the live retrieval, extraction and answering code.

The unit of retrieval is a document section, identified as "<filename>#<heading>".
"""
import logging
import re
import time

from sqlalchemy import func, select

from app.agents import research
from app.core.config import get_settings
from app.core.db import session_scope, utcnow
from app.extraction.schemas import PROMPT_VERSION, RULES_VERSION
from app.extraction.validation import locate
from app.models import Document, EvaluationDataset, EvaluationResult, EvaluationRun, ProcessingJob, Workspace
from app.retrieval import hybrid, vectorless
from app.retrieval.embeddings import embed, embedding_id
from app.services import taxonomy
from app.services.pipeline import extract_candidates, load_nodes, load_pages, retrieve_all

from .metrics import mean, mrr, ndcg, percentile, precision_at, recall_at

log = logging.getLogger("regulens.eval")
TOLERANCE = 0.02


def run_evaluation(run_id: str):
    t0 = time.perf_counter()
    with session_scope() as db:
        run = db.get(EvaluationRun, run_id)
        run.status = "running"
        ws, k = run.workspace_id, run.config.get("k", 5)
        ds = db.get(EvaluationDataset, run.dataset_id)
        items = ds.items
        tv = taxonomy.active(db, ws)
        cfg = db.get(Workspace, ws).settings or {}
        s = get_settings()
        run.config = {**run.config, "k": k, "taxonomy_version": tv.version, "embedding": embedding_id(),
                      "reranker": s.reranker_model if s.reranker != "none" else None,
                      "extractor": s.llm_model if s.llm_enabled else RULES_VERSION,
                      "prompt_version": PROMPT_VERSION if s.llm_enabled else RULES_VERSION,
                      "generator": s.llm_model if s.llm_enabled else "extractive", "vectorless": vectorless.ENGINE_VERSION,
                      "vectorless_config": {**vectorless.DEFAULTS, **(cfg.get("vectorless") or {})},
                      "hybrid_config": {**hybrid.DEFAULTS, **(cfg.get("hybrid") or {})}}
        content = tv.content

    with session_scope() as db:
        docs = {d.filename: d for d in db.scalars(select(Document).where(Document.workspace_id == ws, Document.status == "completed"))}
        needed = {r["document"] for it in items for r in it.get("relevant", [])} | {it["document"] for it in items if it.get("document")}
        if missing := sorted(needed - docs.keys()):
            raise RuntimeError(f"The dataset needs documents that are not processed: {', '.join(missing)}")
        names = {d.id: f for f, d in docs.items()}
        nodes = {f: load_nodes(db, docs[f].id) for f in needed}
        corpus_docs = list(docs.values())
        # Distractors matter: search everything in the workspace, not only labelled files.
        all_nodes = {d.id: load_nodes(db, d.id) for d in corpus_docs}
        for it in items:
            for r in it.get("relevant", []):
                if not any(n["heading"] == r["heading"] for n in nodes[r["document"]]):
                    raise RuntimeError(f"Label error in {it['id']}: no section {r['heading']!r} in {r['document']}")
        embed(["warm up"], query=True)
        hybrid.search(db, ws, "warm up")  # load models so that latency is not a cold start

        results: list[EvaluationResult] = []
        cats = {c["id"]: c for c in content["categories"]}
        for it in [x for x in items if x["kind"] == "retrieval" and x.get("answerable", True)]:
            rel = {f"{r['document']}#{r['heading']}" for r in it["relevant"]}
            for strat in ("vector", "vectorless", "hybrid"):
                t = time.perf_counter()
                if strat == "vectorless":
                    if it.get("category") not in cats:
                        continue
                    found = [(m.score, f"{names[did]}#{m.heading}") for did, ns in all_nodes.items()
                             for m in vectorless.retrieve(ns, cats[it["category"]], cfg.get("vectorless"))]
                    ranked = [x for _, x in sorted(found, key=lambda x: -x[0])]
                else:
                    hits, _ = hybrid.search(db, ws, it["question"], strat, None, {**(cfg.get("hybrid") or {}), "top_k": 16})
                    ranked = list(dict.fromkeys(f"{h.document.filename}#{h.node.heading}" for h in hits))
                ms = (time.perf_counter() - t) * 1000
                results.append(EvaluationResult(run_id=run_id, item_id=it["id"], strategy=strat, metrics={
                    "precision": precision_at(ranked, rel, k), "recall": recall_at(ranked, rel, k), "mrr": mrr(ranked, rel),
                    "ndcg": ndcg(ranked, rel, k), "latency_ms": round(ms, 2), "miss": float(not set(ranked[:k]) & rel)},
                    detail={"question": it["question"], "category": it.get("category"), "relevant": sorted(rel), "ranked": ranked[:k]}))

        retrieval = {}
        for strat in ("vector", "vectorless", "hybrid"):
            for scope in ("known_signals", "all"):
                rs = [r for r in results if r.strategy == strat and (scope == "all" or r.detail["category"])]
                if strat == "vectorless" and scope == "all":
                    continue  # this engine does not answer free-form questions
                lat = [r.metrics["latency_ms"] for r in rs]
                retrieval.setdefault(scope, {})[strat] = {
                    "n": len(rs), **{m: mean(r.metrics[m] for r in rs) for m in ("precision", "recall", "mrr", "ndcg")},
                    "misses": int(sum(r.metrics["miss"] for r in rs)), "latency_p50_ms": percentile(lat, .5), "latency_p95_ms": percentile(lat, .95)}

        extraction, ex_results = _extraction(db, run_id, items, docs, nodes, content, cfg)
        generation, gen_results = _generation(db, run_id, ws, items)
        jobs = dict(db.execute(select(ProcessingJob.status, func.count()).where(ProcessingJob.workspace_id == ws).group_by(ProcessingJob.status)).all())
        metrics = {"retrieval": retrieval, "extraction": extraction, "generation": generation,
                   "operations": {"failed_jobs": jobs.get("failed", 0), "completed_jobs": jobs.get("completed", 0),
                                  "documents_in_corpus": len(corpus_docs)}}
        prev = db.scalar(select(EvaluationRun).where(EvaluationRun.workspace_id == ws, EvaluationRun.status == "completed",
                                                     EvaluationRun.id != run_id).order_by(EvaluationRun.created_at.desc()).limit(1))
        run = db.get(EvaluationRun, run_id)
        db.add_all(results + ex_results + gen_results)
        run.metrics = metrics
        run.regressions = regressions(prev.metrics, metrics) if prev and prev.dataset_id == run.dataset_id else []
        run.status, run.duration_ms = "completed", (time.perf_counter() - t0) * 1000
        run.updated_at = utcnow()


def _norm(v):
    return re.sub(r"[\s,]+", "", str(v)).lower() if v is not None else None


def _extraction(db, run_id, items, docs, nodes, content, cfg):
    """Re-runs extraction on cached trees and compares it with labels."""
    out, tp = [], 0
    n_pred = n_exp = fields_ok = fields_n = quotes_ok = quotes_n = pages_ok = pages_n = 0
    tin = tout = cost = 0
    t = time.perf_counter()
    for it in [x for x in items if x["kind"] == "extraction"]:
        f = it["document"]
        pages = load_pages(db, docs[f].id)
        valid, _, _, usage, _ = extract_candidates(nodes[f], pages, content, retrieve_all(nodes[f], content, cfg.get("vectorless")),
                                                   bool(docs[f].facility_name), get_settings().llm_enabled)
        if usage:
            tin, tout, cost = tin + usage.tokens_in, tout + usage.tokens_out, cost + usage.cost
        left, matched, wrong = list(valid), [], []
        for exp in it["signals"]:
            def fits(v, strict):
                c = v.candidate
                return c.signal_type == exp["type"] and (not strict or all(_norm(getattr(c, x)) == _norm(y) for x, y in exp.get("fields", {}).items()
                                                                          if x in ("previous_value", "new_value")))
            hit = next((v for v in left if fits(v, True)), None) or next((v for v in left if fits(v, False)), None)
            for fld, val in exp.get("fields", {}).items():
                got = getattr(hit.candidate, fld) if hit else None
                fields_n += 1
                if _norm(got) == _norm(val):
                    fields_ok += 1
                else:
                    wrong.append({"signal": exp["type"], "field": fld, "expected": val, "got": got})
            if hit:
                left.remove(hit)
                matched.append(exp["type"])
                pages_n += 1
                pages_ok += bool({e.page for e in hit.evidence} & set(exp["pages"]))
        for v in valid:
            for e in v.evidence:
                quotes_n += 1
                quotes_ok += locate(e.quote, pages[e.page]) is not None
        tp += len(matched)
        n_pred += len(valid)
        n_exp += len(it["signals"])
        out.append(EvaluationResult(run_id=run_id, item_id=it["id"], strategy="extraction", metrics={
            "expected": len(it["signals"]), "predicted": len(valid), "matched": len(matched)}, detail={
            "document": f, "unexpected": [f"{v.candidate.signal_type}: {v.candidate.title}" for v in left],
            "missed": [e["type"] for e in it["signals"] if matched.count(e["type"]) < [x["type"] for x in it["signals"]].count(e["type"])],
            "field_errors": wrong}))

    def r(a, b):
        return round(a / b, 4) if b else None
    return {"documents": len(out), "expected_signals": n_exp, "predicted_signals": n_pred, "signal_precision": r(tp, n_pred),
            "signal_recall": r(tp, n_exp), "field_accuracy": r(fields_ok, fields_n), "citation_page_accuracy": r(pages_ok, pages_n),
            "quotation_verification": r(quotes_ok, quotes_n), "tokens_in": tin, "tokens_out": tout, "cost_usd": cost,
            "processing_ms_per_document": r((time.perf_counter() - t) * 1000, len(out))}, out


def _generation(db, run_id, ws, items):
    out, faith, relv, ctx, abst_ok, abst_n, lat = [], [], [], [], 0, 0, []
    over = 0
    for it in [x for x in items if x["kind"] == "retrieval"]:
        t = time.perf_counter()
        a = research.run(db, ws, it["question"], trace_run=False)
        lat.append((time.perf_counter() - t) * 1000)
        m: dict = {"answered": a["sufficient"]}
        if not it.get("answerable", True):
            abst_n += 1
            abst_ok += not a["sufficient"]
        elif not a["sufficient"]:
            over += 1
        else:
            by_n = {c["n"]: c for c in a["citations"]}
            sup = []
            for c in a["claims"]:
                want = set(hybrid.tokens(c["text"]))
                have = set(hybrid.tokens(" ".join(by_n[n]["quote"] for n in c["citations"])))
                sup.append(len(want & have) / len(want) if want else 1)
            m["faithfulness"] = mean(sup)
            q, v = embed([it["question"]], query=True)[0], embed([a["answer"][:2000]])[0]
            m["answer_relevance"] = round(sum(x * y for x, y in zip(q, v)), 4)
            rel = {(r["document"], r["heading"]) for r in it["relevant"]}
            files = {d.id: d.filename for d in db.scalars(select(Document).where(Document.workspace_id == ws))}
            cited = {(files[c["document_id"]], c["section_path"][-1]) for c in a["citations"]}
            m["context_relevance"] = round(len(cited & rel) / len(cited), 4) if cited else 0.0
            faith.append(m["faithfulness"])
            relv.append(m["answer_relevance"])
            ctx.append(m["context_relevance"])
        out.append(EvaluationResult(run_id=run_id, item_id=it["id"], strategy="generation", metrics=m, detail={
            "question": it["question"], "answerable": it.get("answerable", True), "answer": a["answer"][:600], "strategy": a["strategy"]}))
    n_ans = len(out) - abst_n
    return {"questions": len(out), "faithfulness": mean(faith), "faithfulness_method": "share of claim terms found in the cited quotation (lexical proxy)",
            "answer_relevance": mean(relv), "context_relevance": mean(ctx),
            "abstention_accuracy": round(abst_ok / abst_n, 4) if abst_n else None, "unanswerable_questions": abst_n,
            "answer_rate": round(1 - over / n_ans, 4) if n_ans else None, "latency_p50_ms": percentile(lat, .5), "latency_p95_ms": percentile(lat, .95)}, out


# Higher is better for every tracked metric.
TRACKED = [*[("retrieval", "known_signals", s, m) for s in ("vector", "vectorless", "hybrid") for m in ("precision", "recall", "mrr", "ndcg")],
           *[("extraction", m) for m in ("signal_precision", "signal_recall", "field_accuracy", "citation_page_accuracy", "quotation_verification")],
           *[("generation", m) for m in ("faithfulness", "context_relevance", "abstention_accuracy", "answer_rate")]]


def dig(d, path):
    for p in path:
        d = d.get(p) if isinstance(d, dict) else None
    return d


def regressions(before: dict, after: dict) -> list[dict]:
    out = []
    for path in TRACKED:
        a, b = dig(before, path), dig(after, path)
        if a is not None and b is not None and abs(b - a) > TOLERANCE:
            out.append({"metric": " / ".join(path), "before": a, "after": b, "delta": round(b - a, 4), "regression": b < a})
    return out
