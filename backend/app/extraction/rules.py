"""Local extractor. Interprets the taxonomy's `extraction` block over retrieved nodes only.

It reads stated values and never infers: no match means no signal.
"""
import re

from app.parsing.text import DATE, NUM, PROCESS_UNIT, UNIT, number, parse_date, sentences

from .schemas import Candidate, Quote

FROM_TO = re.compile(rf"\bfrom\s+(?P<a>{NUM})\s*(?P<u1>{UNIT})?\s+to\s+(?P<b>{NUM})\s*(?P<u2>{UNIT})?", re.I)
OLD_COL = re.compile(r"\b(previous|prior|existing|current|old)\b", re.I)
NEW_COL = re.compile(r"\b(revised|new|proposed|amended|modified)\b", re.I)
PRODUCT = re.compile(r"\b(?:per year|/yr|production|manufacture)\s+of\s+([a-z][a-z\- ]{3,60}?)(?=\s+(?:in|at|by|from|to)\b|[.,;]|$)", re.I)
DEADLINE = re.compile(rf"\b(?:no later than|by|before)\s+(?:the\s+)?(?P<d>{DATE.pattern})", re.I)
EFFECTIVE = re.compile(rf"\beffective\s+(?P<d>{DATE.pattern})", re.I)
MONEY = re.compile(rf"\$({NUM})")


def _unit_of(node: dict, sentence: str) -> str | None:
    for text in [*reversed(node["section_path"]), sentence]:
        if m := PROCESS_UNIT.search(text):
            return m.group()
    return None


def _iso(m) -> str | None:
    d = parse_date(m.group("d")) if m else None
    return d.isoformat() if d else None


def _changes(node: dict, subject: re.Pattern):
    """Yield (a, b, unit, label, quote, page)."""
    for seg in node["segments"]:
        if seg["kind"] == "table_row":
            hdr, cells = seg["header"], seg["cells"]
            old = next((i for i, h in enumerate(hdr) if OLD_COL.search(h)), None)
            new = next((i for i, h in enumerate(hdr) if NEW_COL.search(h) and i != old), None)
            if old is None or new is None or max(old, new) >= len(cells) or not subject.search(cells[0]):
                continue
            if not re.search(NUM, cells[old]) or not re.search(NUM, cells[new]):
                continue
            ui = next((i for i, h in enumerate(hdr) if re.search(r"\bunits?\b", h, re.I)), None)
            um = re.search(UNIT, cells[new], re.I)
            unit = cells[ui] if ui is not None and ui < len(cells) else um.group() if um else None
            yield re.search(NUM, cells[old]).group(), re.search(NUM, cells[new]).group(), unit, cells[0], seg["text"], seg["page"]
        else:
            for s in sentences(seg["text"]):
                # The subject must sit in the same sentence, ahead of the numbers it describes.
                for m in FROM_TO.finditer(s):
                    subj = subject.search(s[: m.start()])
                    # "from 2017 to 2023" is a period. A stated limit carries a unit.
                    if subj and (m["u1"] or m["u2"]):
                        yield m["a"], m["b"], m["u2"] or m["u1"], subj.group(), s, seg["page"]


def extract(cat: dict, nodes: list[dict], hypothetical: str | None = None) -> list[Candidate]:
    ex = cat.get("extraction") or {}
    hypo = re.compile(hypothetical, re.I) if hypothetical else None
    fn = _value_changes if ex.get("mode") == "value_change" else _events
    out = fn(cat, ex, nodes)
    for c in out:
        # Table headers such as "Proposed" describe layout, so only prose decides tentativeness.
        if hypo and all(hypo.search(q.quote) for q in c.quotes if " | " not in q.quote) and any(
                " | " not in q.quote for q in c.quotes):
            c.status = "proposed"
            c.title = "Proposed: " + c.title[0].lower() + c.title[1:]
        c.commercial_implications = cat.get("commercial")
        c.compliance_implications = cat.get("compliance")
    return out


def _value_changes(cat, ex, nodes) -> list[Candidate]:
    subject = re.compile(ex["subject"], re.I)
    by_key: dict[tuple, Candidate] = {}
    for n in nodes:
        for a, b, unit, label, quote, page in _changes(n, subject):
            x, y = number(a), number(b)
            if x == y or (ex["direction"] == "increase" and y < x) or (ex["direction"] == "decrease" and y > x):
                continue
            key = (x, y, (unit or "").lower())
            q = Quote(node_id=n["id"], page=page, quote=quote)
            if key in by_key:
                if quote not in [z.quote for z in by_key[key].quotes]:
                    by_key[key].quotes.append(q)
                    by_key[key].trigger_count += 1
                continue
            verb = "increased" if y > x else "reduced"
            lab = label[0].upper() + label[1:]
            pm = PRODUCT.search(quote)
            u = f" {unit}" if unit else ""
            is_limit = ex["direction"] == "any"
            pct = f" ({(y - x) / x:+.0%})" if x else ""
            name = f"{lab} limit" if is_limit and "limit" not in lab.lower() else "Permitted capacity" if not is_limit else lab
            by_key[key] = Candidate(
                signal_type=cat["id"], title=f"{name} {verb} from {a} to {b}{u}",
                summary=f"{name} {verb} from {a}{u} to {b}{u}{pct}.",
                explanation=f"The document states a previous value of {a} and a new value of {b}{u} under “{n['heading']}”.",
                process_unit=_unit_of(n, quote.split(" from ")[0] if " | " not in quote else ""),
                product=(label if is_limit else pm.group(1).strip() if pm else None),
                previous_value=a, new_value=b, unit=unit, effective_date=_iso(EFFECTIVE.search(quote)), quotes=[q])
    return list(by_key.values())


def _events(cat, ex, nodes) -> list[Candidate]:
    triggers = [re.compile(t, re.I) for t in ex.get("triggers", [])]
    exclude = [re.compile(t, re.I) for t in ex.get("exclude", [])]
    hits = []
    for n in nodes:
        for seg in n["segments"]:
            if seg["kind"] == "table_row":
                continue
            for s in sentences(seg["text"]):
                if any(t.search(s) for t in triggers) and not any(x.search(s) for x in exclude):
                    hits.append((n, seg["page"], s))
    if not hits:
        return []
    hits.sort(key=lambda h: h[0]["position"])
    quotes, joined = [], " ".join(h[2] for h in hits)
    for n, page, s in hits[:4]:
        quotes.append(Quote(node_id=n["id"], page=page, quote=s))
    money = MONEY.search(joined) if cat["id"] == "ENFORCEMENT_ACTION" else None
    deadlines = [_iso(m) for m in DEADLINE.finditer(joined)] if "deadline" in cat.get("fields", []) else []
    product = PRODUCT.search(joined) if "product" in cat.get("fields", []) else None
    first = hits[0]
    return [Candidate(
        signal_type=cat["id"], title=cat["label"], summary=" ".join(h[2] for h in hits[:2])[:600],
        explanation=f"{len(hits)} sentence(s) under “{first[0]['heading']}”"
                    f"{' and other sections' if len({h[0]['id'] for h in hits}) > 1 else ''} match the rules for {cat['label'].lower()}.",
        process_unit=_unit_of(first[0], first[2]), product=product.group(1).strip() if product else None,
        new_value=money.group(1) if money else None, unit="USD" if money else None,
        effective_date=_iso(EFFECTIVE.search(joined)), deadline=min(deadlines) if deadlines else None,
        conditions=[h[2] for h in hits if re.search(r"\bshall\b", h[2])][:4], quotes=quotes, trigger_count=len(hits))]
