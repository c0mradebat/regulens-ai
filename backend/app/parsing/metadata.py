"""Document metadata from labelled fields on the first pages. Absent fields stay null."""
import re

from .parser import Parsed
from .text import parse_date

LABELS = {
    "facility_name": ["facility name", "name of facility", "facility", "plant name"],
    "company_name": ["permittee", "respondent", "applicant", "operator", "owner/operator", "company"],
    "permit_number": ["permit number", "permit no.", "permit no", "permit id"],
    "amends_permit": ["amends permit", "supersedes permit"],
    "agency": ["issuing agency", "agency", "issuing authority"],
    "jurisdiction": ["jurisdiction", "state"],
    "document_type": ["document type"],
    "publication_date": ["publication date", "date issued", "issue date", "date of issuance"],
    "effective_date": ["effective date"],
}
KNOWN = sorted(((lab, f) for f, labs in LABELS.items() for lab in labs), key=lambda x: -len(x[0]))


def extract_metadata(parsed: Parsed) -> dict:
    out: dict = {}
    strong = [b for p in parsed.pages[:2] for b in p.blocks]
    for b in strong:
        pair = None
        if b.kind == "table_row" and b.cells and len(b.cells) == 2:
            pair = (b.cells[0], b.cells[1])
        elif b.kind == "table_row" and b.cells and len(b.cells) > 2:
            continue
        elif m := re.match(r"^([A-Za-z/. ]{3,30}):\s+(.{2,200})$", b.text):
            pair = m.groups()
        # Scans lose cell boundaries: "Facility Name Ardmore Cement Plant"
        elif len(b.text) < 120 and not b.text.endswith("."):
            for lab, _ in KNOWN:
                if " " in lab and b.text.lower().startswith(lab + " ") or (
                        lab in ("permittee", "jurisdiction", "respondent", "applicant")
                        and b.text.lower().startswith(lab + " ")):
                    pair = (b.text[: len(lab)], b.text[len(lab):].strip())
                    break
        if not pair:
            continue
        lab = pair[0].strip().lower()
        for known, f in KNOWN:
            if lab == known and f not in out and pair[1]:
                out[f] = pair[1].strip()
    title = next((b.text for b in strong if b.kind == "heading"), None)
    out["title"] = title or next((b.text[:150] for b in strong), None)
    for k in ("publication_date", "effective_date"):
        if k in out:
            d = parse_date(out[k])
            out[k] = d.isoformat() if d else None
    return {k: v for k, v in out.items() if v}


def detect_language(text: str) -> str | None:
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0
        return detect(text[:4000])
    except Exception:
        return None
