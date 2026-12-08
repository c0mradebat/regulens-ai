"""Document pipeline: parse -> tree -> index -> extract -> graph.

Each stage stores its output, so a retry resumes at the stage that failed. Re-running extraction never rewrites an
existing signal: matching fingerprints are kept, and unreviewed signals that no longer reproduce are marked superseded.
"""
import hashlib
import re
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import session_scope, utcnow
from app.core.storage import get_json, get_storage, put_json
from app.extraction import llm_extractor, rules
from app.extraction.schemas import PROMPT_VERSION, RULES_VERSION
from app.extraction.validation import score_confidence, validate
from app.graph.resolution import resolve
from app.graph.store import GraphWriter
from app.models import (Agency, Company, Document, DocumentChunk, DocumentNode, DocumentPage, DocumentVersion, EvidenceReference,
                        Facility, Permit, RegulatoryObligation, RegulatorySignal, Workspace)
from app.observability.trace import Tracer
from app.parsing.metadata import detect_language, extract_metadata
from app.parsing.parser import Parsed, parse
from app.parsing.text import POLLUTANTS, parse_date, sentences
from app.parsing.tree import build_tree
from app.retrieval import hybrid, vectorless
from app.services import scoring, taxonomy
from app.services.llm import LLMError


def node_dict(n: DocumentNode) -> dict:
    return {"id": n.id, "parent_id": n.parent_id, "heading": n.heading, "text": n.text, "summary": n.summary,
            "section_path": n.section_path, "page_start": n.page_start, "page_end": n.page_end, "node_type": n.node_type,
            "child_ids": n.child_ids, "position": n.position, "level": n.level, "entities": n.entities,
            "segments": n.meta.get("segments", [])}


def load_nodes(db: Session, document_id: str) -> list[dict]:
    return [node_dict(n) for n in db.scalars(select(DocumentNode).where(DocumentNode.document_id == document_id)
                                             .order_by(DocumentNode.position))]


def load_pages(db: Session, document_id: str) -> dict[int, str]:
    return {p.number: p.text for p in db.scalars(select(DocumentPage).where(DocumentPage.document_id == document_id))}


def _status(doc_id: str, status: str, error: str | None = None):
    with session_scope() as s:
        d = s.get(Document, doc_id)
        d.status, d.error = status, error


def process_document(doc_id: str, force: bool = False) -> str:
    with session_scope() as s:
        d = s.get(Document, doc_id)
        if not d:
            raise ValueError("Document no longer exists")
        ws, name, key, ftype = d.workspace_id, d.filename, d.storage_key, d.file_type
        prefix = f"{ws}/artifacts/{d.file_hash}"
    tr = Tracer(ws, "document", name, doc_id)
    try:
        with tr.stage("ingestion", filename=name, file_type=ftype) as h:
            data = get_storage().get(key)
            h.outputs = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()[:16]}

        _status(doc_id, "parsing")
        with tr.stage("parsing", parser=get_settings().parser) as h:
            pkey = f"{prefix}/parsed.json"
            if get_storage().exists(pkey) and not force:
                parsed, h.status = Parsed.from_json(get_json(pkey)), "skipped"
            else:
                parsed = parse(data, ftype)
                put_json(pkey, parsed.to_json())
                get_storage().put(f"{prefix}/document.md", parsed.markdown().encode())
            h.provider = parsed.parser
            meta = extract_metadata(parsed)
            h.outputs = {"pages": len(parsed.pages), "ocr_pages": sum(p.ocr for p in parsed.pages), "metadata": meta}
            with session_scope() as s:
                _store_parse(s, doc_id, parsed, meta, prefix)

        _status(doc_id, "building_tree")
        with tr.stage("semantic_tree") as h:
            with session_scope() as s:
                have = s.scalar(select(func.count()).select_from(DocumentNode).where(DocumentNode.document_id == doc_id))
                if have and not force:
                    h.status, h.outputs = "skipped", {"nodes": have}
                else:
                    nodes = build_tree(parsed, s.get(Document, doc_id).title)
                    _store_tree(s, doc_id, nodes, prefix)
                    h.outputs = {"nodes": len(nodes), "max_depth": max(n["level"] for n in nodes)}

        _status(doc_id, "indexing")
        with tr.stage("indexing") as h:
            h.provider = hybrid.embedding_id()
            with session_scope() as s:
                rows = _store_chunks(s, ws, doc_id)
            hybrid.index_chunks(ws, doc_id, rows)
            h.outputs = {"chunks": len(rows), "collection": hybrid.collection()}

        run_extraction(doc_id, tr)
        _status(doc_id, "completed")
        tr.finish()
    except Exception as e:
        _status(doc_id, "failed", str(e)[:500])
        tr.finish("failed", f"{type(e).__name__}: {e}"[:2000])
        raise
    return tr.id


def _store_parse(s: Session, doc_id: str, parsed: Parsed, meta: dict, prefix: str):
    d = s.get(Document, doc_id)
    s.execute(delete(DocumentPage).where(DocumentPage.document_id == doc_id))
    s.add_all(DocumentPage(document_id=doc_id, number=p.number, text=p.text, ocr=p.ocr) for p in parsed.pages)
    text = "\n".join(p.text for p in parsed.pages)
    d.page_count, d.parser, d.ocr_pages = len(parsed.pages), parsed.parser, sum(p.ocr for p in parsed.pages)
    # Connector-supplied metadata is authoritative; parsed values fill the gaps.
    sourced = d.meta.get("source", {})
    d.title = (sourced.get("title") or meta.get("title") or d.filename)[:500]
    d.language = detect_language(text)
    for f in ("agency", "jurisdiction", "document_type", "facility_name", "company_name", "permit_number"):
        v = sourced.get(f) or meta.get(f)
        if v:
            setattr(d, f, v[: {"document_type": 80, "permit_number": 100, "jurisdiction": 200}.get(f, 300)])
    pd = sourced.get("publication_date") or meta.get("publication_date")
    d.publication_date = date.fromisoformat(pd) if pd else None
    text_hash = hashlib.sha256(re.sub(r"\W+", "", text.lower()).encode()).hexdigest()
    d.meta = {**d.meta, "parsed": meta, "text_hash": text_hash}
    for other in s.scalars(select(Document).where(Document.workspace_id == d.workspace_id, Document.id != d.id,
                                                  Document.created_at < d.created_at)):
        if other.meta.get("text_hash") == text_hash:
            d.near_duplicate_of = other.id
            break
    last = s.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc_id).order_by(DocumentVersion.version.desc()).limit(1))
    if not last or last.parser != parsed.parser:
        s.add(DocumentVersion(document_id=doc_id, version=(last.version + 1 if last else 1), file_hash=d.file_hash,
                              parser=parsed.parser, markdown_key=f"{prefix}/document.md", tree_key=f"{prefix}/tree.json"))


def _store_tree(s: Session, doc_id: str, nodes: list[dict], prefix: str):
    s.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
    s.execute(delete(DocumentNode).where(DocumentNode.document_id == doc_id))
    for n in nodes:  # preorder, so each parent is inserted before its children
        s.add(DocumentNode(id=n["id"], document_id=doc_id, parent_id=n["parent_id"], position=n["position"], level=n["level"],
                           heading=n["heading"], text=n["text"], summary=n["summary"], section_path=n["section_path"],
                           page_start=n["page_start"], page_end=n["page_end"], node_type=n["node_type"],
                           entities=n["entities"], child_ids=n["child_ids"], meta={"segments": n["segments"]}))
        s.flush()
    put_json(f"{prefix}/tree.json", nodes)


def _store_chunks(s: Session, ws: str, doc_id: str) -> list[tuple[str, str]]:
    s.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
    rows = []
    for i, c in enumerate(hybrid.make_chunks(load_nodes(s, doc_id))):
        row = DocumentChunk(workspace_id=ws, document_id=doc_id, node_id=c["node_id"], position=i, page=c["page"], text=c["text"])
        s.add(row)
        s.flush()
        rows.append((row.id, hybrid.contextual(c["path"], c["text"])))
    return rows


# ------------------------------------------------------------------ extraction
def retrieve_all(nodes: list[dict], content: dict, cfg: dict | None) -> dict[str, list[vectorless.Match]]:
    return {c["id"]: vectorless.retrieve(nodes, c, cfg) for c in content["categories"]}


def extract_candidates(nodes, pages, content, matches, facility_known, use_llm=False):
    """Pure extraction + validation. Returns (validated, rejected count, extractor id, usage, error)."""
    by_id = {n["id"]: n for n in nodes}
    cats = {c["id"]: c for c in content["categories"]}
    evidence = {cid: [by_id[m.node_id] for m in ms] for cid, ms in matches.items() if ms}
    usage = err = None
    cands = None
    if use_llm:
        try:
            cands, usage = llm_extractor.extract({cid: (cats[cid], ns) for cid, ns in evidence.items()})
        except LLMError as e:
            err = str(e)  # fall back to rules rather than losing the document
    model = get_settings().llm_model if cands is not None else RULES_VERSION
    if cands is None:
        cands = [c for cid, ns in evidence.items() for c in rules.extract(cats[cid], ns, content.get("hypothetical"))]
    ok, rejected = [], 0
    for c in cands:
        v = validate(c, by_id, pages)
        if not v:
            rejected += 1
            continue
        strength = max((m.score for m in matches.get(c.signal_type, []) if m.node_id in {e.node["id"] for e in v.evidence}), default=0)
        mode = (cats[c.signal_type].get("extraction") or {}).get("mode")
        score_confidence(v, strength, facility_known, mode == "value_change")
        ok.append(v)
    return ok, rejected, model, usage, err


def fingerprint(v) -> str:
    c = v.candidate
    parts = [c.signal_type, c.previous_value or "", c.new_value or "", c.unit or ""]
    if not c.previous_value:
        parts.append(re.sub(r"\W+", " ", v.evidence[0].quote.lower()).strip())
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def run_extraction(doc_id: str, tr: Tracer):
    _status(doc_id, "extracting")
    with session_scope() as s:
        d = s.get(Document, doc_id)
        ws = d.workspace_id
        tv = taxonomy.active(s, ws)
        cfg = s.get(Workspace, ws).settings or {}
        nodes, pages = load_nodes(s, doc_id), load_pages(s, doc_id)
        content, tver, facility_known = tv.content, tv.version, bool(d.facility_name)

    with tr.stage("retrieval", strategy="vectorless", taxonomy_version=tver) as h:
        h.provider = vectorless.ENGINE_VERSION
        matches = retrieve_all(nodes, content, cfg.get("vectorless"))
        h.outputs = {"selected": {cid: [{"heading": m.heading, "node_id": m.node_id, "score": m.score, "page": m.page_start,
                                         "why": m.explanation} for m in ms] for cid, ms in matches.items() if ms},
                     "misses": [cid for cid, ms in matches.items() if not ms]}

    with tr.stage("extraction", categories=[c for c, m in matches.items() if m]) as h:
        valid, rejected, model, usage, err = extract_candidates(nodes, pages, content, matches, facility_known,
                                                                get_settings().llm_enabled)
        h.usage(usage)
        h.provider = model
        h.outputs = {"candidates": len(valid) + rejected, "signals": [v.candidate.title for v in valid]}
        if err:
            h.status, h.outputs["fallback"] = "warning", f"LLM unavailable, used rules: {err}"

    with tr.stage("evidence_validation") as h:
        h.outputs = {"verified_quotations": sum(len(v.evidence) for v in valid), "rejected_candidates": rejected,
                     "corrections": [i for v in valid for i in v.issues],
                     "low_confidence": [v.candidate.title for v in valid if v.confidence < 0.6]}
        if rejected or h.outputs["corrections"]:
            h.status = "warning"

    # Stages commit on their own connection, so each wraps (never sits inside) a transaction.
    with tr.stage("impact_scoring") as h, session_scope() as s:
        d = s.get(Document, doc_id)
        h.outputs = _store_signals(s, d, valid, content, tver, model, cfg.get("scoring"), tr.id, _entities(s, d))
        _obligations(s, d, nodes)
    with session_scope() as s:
        gw = GraphWriter(s, ws)
        _graph(s, s.get(Document, doc_id), gw, nodes)
    with tr.stage("knowledge_graph") as h:
        h.outputs = {"entities": len(gw.entities), "relations": len(gw.relations)}
        try:
            h.provider = gw.project()
        except Exception as e:  # SQL stays authoritative, so a Neo4j outage must not fail the document
            h.status, h.outputs["neo4j_error"] = "warning", str(e)[:300]


def _entities(s: Session, d: Document) -> dict:
    co = resolve(s, Company, d.workspace_id, d.company_name)
    fa = resolve(s, Facility, d.workspace_id, d.facility_name, company_id=co.id if co else None, jurisdiction=d.jurisdiction)
    ag = resolve(s, Agency, d.workspace_id, d.agency)
    for num in filter(None, [d.permit_number, d.meta.get("parsed", {}).get("amends_permit")]):
        p = s.scalar(select(Permit).where(Permit.workspace_id == d.workspace_id, Permit.number == num[:100]))
        if not p:
            s.add(Permit(workspace_id=d.workspace_id, number=num[:100], facility_id=fa.id if fa else None, agency_id=ag.id if ag else None))
            s.flush()
    return {"company": co, "facility": fa, "agency": ag}


def _store_signals(s, d, valid, content, tver, model, score_cfg, trace_id, ents) -> dict:
    cats = {c["id"]: c for c in content["categories"]}
    existing = {x.fingerprint: x for x in s.scalars(select(RegulatorySignal).where(RegulatorySignal.document_id == d.id))}
    eff_doc = parse_date(d.meta.get("parsed", {}).get("effective_date"))
    seen, created, kept = set(), [], 0
    for v in valid:
        c, fp = v.candidate, fingerprint(v)
        if fp in seen:
            continue
        seen.add(fp)
        if fp in existing:
            existing[fp].superseded = False
            kept += 1
            continue
        eff, dl = parse_date(c.effective_date) or eff_doc, parse_date(c.deadline)
        imp = scoring.score(cats[c.signal_type], c.previous_value, c.new_value, eff, dl, v.confidence, c.status, utcnow().date(), score_cfg)
        fac, co = ents["facility"], ents["company"]
        title = c.title
        if title.removeprefix("Proposed: ").lower() == cats[c.signal_type]["label"].lower() and fac:
            title = f"{title}: {fac.name}"
        sig = RegulatorySignal(
            workspace_id=d.workspace_id, document_id=d.id, trace_id=trace_id, fingerprint=fp, signal_type=c.signal_type,
            title=title[:500], summary=c.summary, explanation=c.explanation, facility_id=fac.id if fac else None,
            company_id=co.id if co else None, facility_name=fac.name if fac else None, company_name=co.name if co else None,
            permit_number=d.permit_number, agency=d.agency, jurisdiction=d.jurisdiction, process_unit=(c.process_unit or "")[:300] or None,
            product=(c.product or "")[:300] or None, previous_value=(c.previous_value or "")[:100] or None,
            new_value=(c.new_value or "")[:100] or None, unit=(c.unit or "")[:100] or None, effective_date=eff, deadline=dl,
            publication_date=d.publication_date, conditions=c.conditions, commercial_implications=c.commercial_implications,
            compliance_implications=c.compliance_implications, impact_score=imp["score"], impact_original=imp["score"],
            impact_band=imp["band"], impact_provisional=imp["provisional"], impact_components=imp["components"],
            impact_rationale=imp["rationale"], confidence=v.confidence, confidence_factors=v.factors,
            original_output=c.model_dump() | {"validation_issues": v.issues}, extraction_model=model,
            prompt_version=RULES_VERSION if model == RULES_VERSION else PROMPT_VERSION, taxonomy_version=tver)
        s.add(sig)
        s.flush()
        for i, e in enumerate(v.evidence):
            s.add(EvidenceReference(signal_id=sig.id, document_id=d.id, node_id=e.node["id"], position=i, page=e.page,
                                    section_heading=e.node["heading"], section_path=e.node["section_path"], quote=e.quote,
                                    char_start=e.start, char_end=e.end, verified=True))
        created.append({"id": sig.id, "title": title, "impact": imp["score"], "confidence": v.confidence, "rationale": imp["rationale"]})
    gone = [x for f, x in existing.items() if f not in seen and x.review_status == "pending"]
    for x in gone:
        x.superseded = True
    s.flush()
    return {"created": created, "kept": kept, "superseded": [x.id for x in gone]}


OBLIGATION = re.compile(r"\b(?:permittee|respondent|applicant|operator|owner)s?\s+(?:shall|must)\b", re.I)


def _obligations(s, d, nodes):
    s.execute(delete(RegulatoryObligation).where(RegulatoryObligation.document_id == d.id))
    for n in nodes:
        for seg in n["segments"]:
            for sent in sentences(seg["text"]) if seg["kind"] == "text" else []:
                if OBLIGATION.search(sent):
                    m = rules.DEADLINE.search(sent)
                    s.add(RegulatoryObligation(workspace_id=d.workspace_id, document_id=d.id, node_id=n["id"], facility_name=d.facility_name,
                                               text=sent, page=seg["page"], deadline=parse_date(m["d"]) if m else None))


def _graph(s: Session, d: Document, g: GraphWriter, nodes: list[dict]):
    ents = _entities(s, d)
    parsed = d.meta.get("parsed", {})

    def ev(quote=None, page=1):
        return {"document_id": d.id, "document_title": d.title, "page": page, "quote": quote}

    def label_ev(*values):
        """Evidence for header facts: the line on page 1-2 that states the value."""
        for n in nodes[:3]:
            for seg in n["segments"]:
                if any(v and v in seg["text"] for v in values):
                    return ev(seg["text"], seg["page"])
        return ev()

    co = g.entity("Company", ents["company"].id, ents["company"].name) if ents["company"] else None
    fa = g.entity("Facility", ents["facility"].id, ents["facility"].name, jurisdiction=d.jurisdiction, document_id=d.id) if ents["facility"] else None
    ag = g.entity("Agency", ents["agency"].id, ents["agency"].name) if ents["agency"] else None
    rg = g.entity("GeographicRegion", d.jurisdiction)
    pm = g.entity("Permit", d.permit_number, document_id=d.id)
    old = g.entity("Permit", parsed.get("amends_permit"))
    g.relate(co, "OPERATES", fa, label_ev(d.company_name))
    g.relate(fa, "LOCATED_IN", rg, label_ev(d.jurisdiction))
    g.relate(fa, "HAS_PERMIT", pm, label_ev(d.permit_number))
    g.relate(fa, "REGULATED_BY", ag, label_ev(d.agency))
    g.relate(pm, "AMENDS", old, label_ev(parsed.get("amends_permit")))
    pollutant_types = {"EMISSION_LIMIT_CHANGE", "DISCHARGE_LIMIT_CHANGE"}
    for sig in s.scalars(select(RegulatorySignal).where(RegulatorySignal.document_id == d.id, RegulatorySignal.superseded.is_(False),
                                                        RegulatorySignal.review_status != "rejected")):
        first = s.scalar(select(EvidenceReference).where(EvidenceReference.signal_id == sig.id).order_by(EvidenceReference.position).limit(1))
        e = ev(first.quote, first.page) if first else ev()
        event = sig.signal_type in ("COMPLIANCE_VIOLATION", "ENFORCEMENT_ACTION", "PERMIT_REVOKED")
        sn = g.entity("ComplianceEvent" if event else "RegulatorySignal", sig.id, sig.title, signal_id=sig.id, signal_type=sig.signal_type,
                      impact=sig.impact_band, document_id=d.id)
        g.relate(fa, "EXPERIENCED" if event else "AFFECTED_BY", sn, e)
        g.relate(sn, "REFERENCES", pm, e)
        pu = g.entity("ProcessUnit", f"{fa.key}:{sig.process_unit}" if fa and sig.process_unit else None, sig.process_unit)
        g.relate(sn, "ASSOCIATED_WITH", pu, e)
        g.relate(fa, "ASSOCIATED_WITH", pu, e)
        if sig.signal_type in pollutant_types and sig.product:
            pname = next((p for p in POLLUTANTS if p in sig.product.lower()), sig.product.lower())
            g.relate(sn, "ASSOCIATED_WITH", g.entity("Pollutant", pname, pname), e)
        elif sig.product:
            pr = g.entity("Product", sig.product.lower(), sig.product)
            final = sig.original_output.get("status") != "proposed"
            g.relate(pm if pm and final else sn, "PERMITS_ACTIVITY" if pm and final else "ASSOCIATED_WITH", pr, e)
            if final:
                g.relate(fa, "PRODUCES", pr, e)
