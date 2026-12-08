from datetime import date

import pytest
from conftest import SAMPLES

from app.evaluation.metrics import mrr, ndcg, precision_at, recall_at
from app.evaluation.runner import regressions
from app.extraction import rules
from app.extraction.schemas import Candidate, Quote
from app.extraction.validation import locate, validate
from app.graph.resolution import normalize, same
from app.parsing.metadata import extract_metadata
from app.parsing.parser import ParseError, parse
from app.parsing.text import parse_date, sentences
from app.parsing.tree import build_tree
from app.retrieval import hybrid, vectorless
from app.services import scoring, taxonomy

TAX = taxonomy.default_content()
CATS = {c["id"]: c for c in TAX["categories"]}


def load(name):
    p = parse((SAMPLES / name).read_bytes(), name.rsplit(".", 1)[1])
    return p, build_tree(p, extract_metadata(p)["title"])


@pytest.fixture(scope="module")
def amendment():
    return load("port-linden-air-permit-amendment-2026.pdf")


def signals(cid, nodes):
    by = {n["id"]: n for n in nodes}
    return rules.extract(CATS[cid], [by[m.node_id] for m in vectorless.retrieve(nodes, CATS[cid])], TAX["hypothetical"])


# ---------------------------------------------------------------- parsing
def test_pages_and_running_headers(amendment):
    p, _ = amendment
    assert [x.number for x in p.pages] == [1, 2, 3]
    assert "85,000 tons per year to 120,000" in p.pages[1].text and "85,000" not in p.pages[0].text
    assert not any("SYNTHETIC" in x.text for x in p.pages)


def test_table_rows_keep_their_headers(amendment):
    row = next(b for b in amendment[0].pages[1].blocks if b.kind == "table_row" and "NOx" in b.text)
    assert row.header == ["Pollutant", "Previous Limit", "Revised Limit", "Unit"]
    assert row.cells[1:3] == ["42.0", "38.5"]


def test_scan_uses_ocr():
    p, nodes = load("ardmore-cement-capacity-reduction-2026.pdf")
    assert p.pages[0].ocr and "640,000" in p.pages[0].text
    m = extract_metadata(p)
    assert (m["facility_name"], m["permit_number"], m["jurisdiction"]) == ("Ardmore Cement Plant", "AP-5102-M4", "State of North Tamarack")


def test_docx_and_markdown():
    p, _ = load("port-linden-compliance-report-2025.docx")
    assert "79,410" in p.pages[0].text
    t = build_tree(parse(b"# Permit\n\n## Limits\n\nCopper is 1 mg/L.\n\n## Other\n\nText.", "md"), "Permit")
    assert [n["section_path"] for n in t] == [["Permit"], ["Permit", "Limits"], ["Permit", "Other"]]


@pytest.mark.parametrize("data,kind", [(b"%PDF-1.4 broken", "pdf"), (b"   ", "txt")])
def test_unreadable_files(data, kind):
    with pytest.raises(ParseError):
        parse(data, kind)


def test_sentences_and_dates():
    assert sentences("Run by Acme, Inc. in Ohio at 4.5 tons. Done now.") == ["Run by Acme, Inc. in Ohio at 4.5 tons.", "Done now."]
    assert parse_date("effective March 3, 2027.") == date(2027, 3, 3)
    assert parse_date("February 31, 2026") is None


# ---------------------------------------------------------------- tree
def test_value_stays_under_its_heading(amendment):
    nodes = amendment[1]
    holders = [n for n in nodes if "120,000" in n["text"]]
    assert [n["section_path"][1:] for n in holders] == [["3. Proposed Modification", "3.1 Production Capacity - Process Unit A"]]
    assert holders[0]["page_start"] == 2


def test_tree_is_consistent(amendment):
    nodes = amendment[1]
    by = {n["id"]: n for n in nodes}
    assert nodes[0]["parent_id"] is None
    for n in nodes[1:]:
        assert n["id"] in by[n["parent_id"]]["child_ids"]
        assert by[n["parent_id"]]["position"] < n["position"]
        assert by[n["parent_id"]]["page_end"] >= n["page_end"]
        assert n["summary"]


# ---------------------------------------------------------------- taxonomy + vectorless
def test_taxonomy_is_complete():
    taxonomy.validate_content(TAX)
    assert len(CATS) == 15


@pytest.mark.parametrize("bad", [{"categories": []}, {"categories": [{"id": "lower", "label": "x", "description": "x"}]},
                                 {"categories": [{"id": "BAD_RX", "label": "x", "description": "x", "extraction": {"mode": "event", "triggers": ["("]}}]}])
def test_taxonomy_rejects_invalid(bad):
    with pytest.raises(taxonomy.TaxonomyError):
        taxonomy.validate_content(bad)


def test_phrase_matching():
    rx = vectorless.phrase_regex
    assert rx("emission limit").search("Emission  Limits") and rx("increas*").search("increased")
    assert not rx("lead").search("misleading")


def test_retrieval_is_deterministic_and_explained(amendment):
    a, b = (vectorless.retrieve(amendment[1], CATS["CAPACITY_INCREASE"]) for _ in range(2))
    assert a == b
    assert a[0].heading.startswith("3.1") and a[0].vocabulary and a[0].explanation
    assert a[0].score == pytest.approx(sum(x["points"] for x in a[0].breakdown))


def test_retrieval_miss_and_vocabulary_update(amendment):
    cat = CATS["ENFORCEMENT_ACTION"]
    assert vectorless.retrieve(amendment[1], cat) == []
    assert vectorless.retrieve(amendment[1], {**cat, "terms": cat["terms"] + ["catalyst feed train"]})


def test_related_words_alone_do_not_match():
    n = {"id": "a", "parent_id": None, "heading": "X", "summary": "", "text": "throughput throughput", "node_type": "section", "child_ids": [], "position": 0,
         "section_path": ["X"], "page_start": 1, "page_end": 1}
    assert vectorless.retrieve([n], {"terms": ["capacity cap"], "related_terms": ["throughput"]}) == []


def test_generic_word_does_not_route():
    assert "NEW_FACILITY" not in vectorless.categories_for_question("Which facilities have repeated problems?", TAX)


# ---------------------------------------------------------------- extraction + validation
def test_capacity_extraction(amendment):
    (c,) = signals("CAPACITY_INCREASE", amendment[1])
    assert (c.previous_value, c.new_value, c.unit, c.process_unit) == ("85,000", "120,000", "tons per year", "Process Unit A")
    assert signals("CAPACITY_DECREASE", amendment[1]) == []


def test_unchanged_table_row_is_not_a_signal(amendment):
    assert {(c.previous_value, c.new_value) for c in signals("EMISSION_LIMIT_CHANGE", amendment[1])} == {("42.0", "38.5"), ("61.0", "74.0")}


def test_a_period_is_not_a_limit_change():
    """Regression: found in a real Federal Register notice."""
    n = _node("The submittal documents changes in NOX and VOC emissions from 2017 to 2023 for the area.") | {"position": 0}
    assert rules.extract(CATS["EMISSION_LIMIT_CHANGE"], [n]) == []


def test_negated_violations_are_not_signals():
    _, nodes = load("port-linden-compliance-report-2025.docx")
    assert all(not signals(c, nodes) for c in CATS)


def test_boilerplate_is_not_a_signal():
    _, nodes = load("port-linden-air-permit-2024.pdf")
    assert not signals("COMPLIANCE_VIOLATION", nodes) and not signals("PERMIT_REVOKED", nodes)


def test_proposals_are_flagged():
    (c,) = signals("CAPACITY_INCREASE", load("ridgeway-expansion-impact-assessment-2026.pdf")[1])
    assert c.status == "proposed"


def _node(text, page=2):
    return {"id": "n", "heading": "H", "section_path": ["H"], "text": text, "segments": [{"page": page, "text": text, "kind": "text"}]}


def cand(quote, page=2, **kw):
    return Candidate(signal_type="CAPACITY_INCREASE", title="t", summary="s", quotes=[Quote(node_id="n", page=page, quote=quote)], **kw)


def test_citation_validation():
    text = "Capacity rises from 10 tons to 20 tons."
    nodes, pages = {"n": _node(text)}, {1: "Other page.", 2: "Intro.\n" + text}
    v = validate(cand(text), nodes, pages)
    assert pages[2][v.evidence[0].start:v.evidence[0].end] == text
    assert validate(cand("Capacity rises from 10 tons to 99 tons."), nodes, pages) is None  # invented quotation
    v = validate(cand(text, page=1), nodes, pages)  # wrong page
    assert v.evidence[0].page == 2 and v.issues
    v = validate(cand(text, previous_value="10", new_value="500"), nodes, pages)  # value not in the quotation
    assert (v.candidate.previous_value, v.candidate.new_value) == ("10", None)
    assert validate(Candidate(signal_type="X", title="t", summary="s", quotes=[Quote(node_id="zzz", page=2, quote=text)]), nodes, pages) is None


def test_locate_tolerates_only_whitespace():
    assert locate("a b", "x a\n b y") and not locate("a b", "a, b")


# ---------------------------------------------------------------- scoring
def _score(**kw):
    a = dict(prev="100", new="140", effective=None, deadline=None, confidence=.9, status="final", today=date(2026, 12, 8)) | kw
    return scoring.score(CATS["CAPACITY_INCREASE"], **a)


def test_score_is_explained_and_bounded():
    r = _score()
    assert r["score"] == pytest.approx(sum(c["value"] * c["weight"] for c in r["components"]), abs=.6)
    assert 0 <= r["score"] <= 100 and len(r["components"]) == 4
    assert _score(new="1000")["score"] > r["score"]
    assert _score(deadline=date(2026, 12, 20))["score"] > r["score"]


def test_confidence_does_not_change_impact_but_flags_it():
    hi, lo = _score(confidence=.9), _score(confidence=.2)
    assert hi["score"] == lo["score"] and lo["provisional"] and not hi["provisional"]


@pytest.mark.parametrize("s,b", [(80, "critical"), (79, "high"), (60, "high"), (59, "medium"), (35, "medium"), (34, "low"), (0, "low")])
def test_bands(s, b):
    assert scoring.band(s) == b


# ---------------------------------------------------------------- entity resolution
def test_entity_resolution():
    assert same(normalize("Halvorsen Materials Group, Inc."), normalize("HALVORSEN MATERIALS GROUP INC"))
    assert not same(normalize("Linden Plant 2"), normalize("Linden Plant 3"))
    assert not same(normalize("Ridgeway Resins"), normalize("Brackwater Coatings"))


# ---------------------------------------------------------------- misc
def test_chunks_keep_page_and_parent(amendment):
    ch = hybrid.make_chunks(amendment[1])
    c = next(c for c in ch if "120,000" in c["text"])
    assert c["page"] == 2 and c["path"][-1].startswith("3.1")


def test_metrics():
    r = ["a", "x", "b"]
    assert precision_at(r, {"a", "b"}, 2) == .5 and recall_at(r, {"a", "b"}, 3) == 1 and mrr(["x", "a"], {"a"}) == .5
    assert ndcg(["a", "b"], {"a", "b"}, 5) == 1 and ndcg(["x"], {"a"}, 5) == 0


def test_regression_detection():
    r = regressions({"extraction": {"signal_recall": .9, "field_accuracy": .9}}, {"extraction": {"signal_recall": .8, "field_accuracy": .91}})
    assert [(x["metric"], x["regression"]) for x in r] == [("extraction / signal_recall", True)]
