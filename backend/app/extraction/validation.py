"""Evidence validation and confidence. A candidate with no verifiable quotation is discarded."""
import re
from dataclasses import dataclass, field

from .schemas import Candidate


@dataclass
class Evidence:
    node: dict
    page: int
    quote: str
    start: int
    end: int


@dataclass
class Validated:
    candidate: Candidate
    evidence: list[Evidence]
    confidence: float = 0
    factors: list[dict] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


def locate(quote: str, text: str) -> tuple[int, int] | None:
    """Exact match, tolerant only of whitespace."""
    words = quote.split()
    if not words:
        return None
    m = re.search(r"\s+".join(map(re.escape, words)), text)
    return m.span() if m else None


def validate(c: Candidate, nodes: dict[str, dict], pages: dict[int, str]) -> Validated | None:
    v = Validated(c.model_copy(deep=True), [])
    for q in c.quotes:
        node = nodes.get(q.node_id)
        if not node or len(q.quote.strip()) < 8:
            v.issues.append("Dropped a quotation that references an unknown section or is too short")
            continue
        own = [p for p in sorted({s["page"] for s in node["segments"]}) if p in pages]
        # The quotation must sit in the cited node; a wrong page number is corrected from the text itself.
        hit = next(((p, span) for p in sorted(own, key=lambda p: p != q.page) if (span := locate(q.quote, pages[p]))
                    and locate(q.quote, node["text"])), None)
        if not hit:
            v.issues.append(f"Dropped an unverifiable quotation: {q.quote[:80]!r}")
            continue
        page, (a, b) = hit
        if page != q.page:
            v.issues.append(f"Corrected a citation from page {q.page} to page {page}")
        v.evidence.append(Evidence(node, page, pages[page][a:b], a, b))
    if not v.evidence:
        return None
    body = " ".join(e.quote for e in v.evidence)
    for f in ("previous_value", "new_value"):
        val = getattr(v.candidate, f)
        digits = re.search(r"\d[\d,]*(?:\.\d+)?", val) if val else None
        if val and not re.search(rf"(?<![\d.,]){re.escape(digits.group() if digits else val)}(?![\d])", body):
            setattr(v.candidate, f, None)
            v.issues.append(f"Removed {f}: {val!r} does not appear in the evidence")
    return v


def score_confidence(v: Validated, retrieval_score: float, facility_known: bool, value_change: bool):
    """Strength of the evidence, independent of impact. A heuristic, not a probability."""
    c, f = v.candidate, []

    def add(label, pts):
        f.append({"factor": label, "points": round(pts, 2)})

    add("Quotation verified in source text", 0.40)
    add(f"Retrieval match strength ({retrieval_score:g})", 0.20 * min(1, retrieval_score / 12))
    if value_change:
        n = sum(bool(x) for x in (c.previous_value, c.new_value, c.unit))
        add(f"{n} of 3 value fields stated", 0.25 * n / 3)
    else:
        add("Explicit event wording", 0.20)
        if c.trigger_count > 1:
            add("Corroborated by more than one sentence", 0.05)
    if facility_known:
        add("Facility identified", 0.10)
    if c.status == "final":
        add("Stated as final", 0.05)
    else:
        add("Proposed or conditional wording", -0.25)
    if any(s.get("ocr") for e in v.evidence for s in e.node["segments"]):
        add("Text recovered by OCR", -0.10)
    if v.issues:
        add("Validation corrected the extraction", -0.10)
    v.factors = f
    v.confidence = round(max(0.05, min(0.98, sum(x["points"] for x in f))), 2)
