"""Shared text primitives: sentences, dates, quantities, entities."""
import re
from datetime import date, datetime

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = re.compile(rf"\b(?:(?:{MONTHS})\s+\d{{1,2}},\s+\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}/\d{{1,2}}/\d{{4}})\b")
NUM = r"\d[\d,]*(?:\.\d+)?"
UNIT = (r"(?:(?:million|billion)\s+)?(?:short tons|metric tons|tonnes|tons|pounds|lbs?|kilograms|gallons|barrels|units|"
        r"megawatts|MW|mg/L|µg/L|ug/L|ppmvd|ppm|ppb|percent|%)(?:\s*(?:per|/)\s*(?:year|month|day|hour|yr|hr|MMBtu))?")
QUANTITY = re.compile(rf"(?<![\w.]){NUM}\s*{UNIT}", re.I)
POLLUTANTS = ["nitrogen oxides", "volatile organic compounds", "particulate matter", "sulfur dioxide", "carbon monoxide",
              "copper", "zinc", "lead", "total suspended solids", "oil and grease", "nickel compounds", "epichlorohydrin"]
PROCESS_UNIT = re.compile(r"\b(Process Unit [A-Z0-9]+|Outfall \d+|Kiln \d+|Boiler [A-Z0-9-]+|Line \d+|Tank [A-Z0-9-]+)\b")
PERMIT = re.compile(r"\b[A-Z]{2,5}-\d{2,4}(?:-[A-Z0-9]+)*\b")
ABBR = re.compile(r"\b(?:Inc|LLC|Corp|Co|Ltd|No|Nos|U\.S|Sec|Dr|Mr|Ms|St|et al|e\.g|i\.e|vs|approx|[A-Z])\.$")


def sentences(text: str) -> list[str]:
    parts, start = [], 0
    for m in re.finditer(r"[.!?][\"')]?\s+(?=[A-Z0-9\"(])", text):
        if ABBR.search(text[start:m.start() + 1]):
            continue
        parts.append(text[start:m.end()].strip())
        start = m.end()
    parts.append(text[start:].strip())
    return [p for p in parts if p]


def parse_date(s: str | None) -> date | None:
    m = DATE.search(s or "")
    if not m:
        return None
    for f in ("%B %d, %Y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(re.sub(r"\s+", " ", m.group()), f).date()
        except ValueError:
            pass
    return None


def number(s: str | None) -> float | None:
    m = re.search(NUM, s or "")
    return float(m.group().replace(",", "")) if m else None


def entities(text: str) -> dict:
    low = text.lower()

    def uniq(rx):
        return list(dict.fromkeys(m.group() for m in rx.finditer(text)))[:12]

    e = {"permits": uniq(PERMIT), "process_units": uniq(PROCESS_UNIT), "quantities": uniq(QUANTITY), "dates": uniq(DATE),
         "pollutants": [p for p in POLLUTANTS if re.search(rf"\b{p}\b", low)]}
    return {k: v for k, v in e.items() if v}
