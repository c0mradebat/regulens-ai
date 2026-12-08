"""File -> ordered blocks per page.

Each page's canonical text is exactly the newline-joined text of its blocks. Quotations are later
verified against that text, so character offsets are exact by construction.
"""
import io
import logging
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from app.core.config import get_settings

log = logging.getLogger("regulens.parsing")
CAPTION = re.compile(r"^(table|figure|exhibit)\s+[\dA-Z.\-]+\s*[—–:.\-]", re.I)
NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,4})\.?\s+[A-Z]")


@dataclass
class Block:
    kind: str  # heading | text | table_row
    text: str
    level: int = 0
    table: int | None = None  # table index within the page
    header: list[str] | None = None  # column headers, for table rows
    cells: list[str] | None = None


@dataclass
class Page:
    number: int
    blocks: list[Block] = field(default_factory=list)
    ocr: bool = False

    @property
    def text(self) -> str:
        return "\n".join(b.text for b in self.blocks)


@dataclass
class Parsed:
    pages: list[Page]
    parser: str

    def to_json(self):
        return {"parser": self.parser, "pages": [asdict(p) for p in self.pages]}

    @classmethod
    def from_json(cls, d):
        return cls([Page(p["number"], [Block(**b) for b in p["blocks"]], p["ocr"]) for p in d["pages"]], d["parser"])

    def markdown(self) -> str:
        out = []
        for p in self.pages:
            out.append(f"<!-- page {p.number} -->")
            prev = None
            for b in p.blocks:
                if b.kind == "heading":
                    out.append(f"{'#' * min(b.level + 1, 6)} {b.text}")
                elif b.kind == "table_row":
                    if b.table != prev:
                        out.append("| " + " | ".join(b.header or []) + " |\n|" + "---|" * len(b.header or []))
                    out[-1] += "\n| " + " | ".join(b.cells or []) + " |"
                else:
                    out.append(b.text)
                prev = b.table
        return "\n\n".join(out)


class ParseError(RuntimeError):
    """Message is safe to show to the user."""


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("­", "").replace("\x00", "")).strip()


def numbered_level(text: str) -> int | None:
    m = NUMBERED.match(text)
    return m.group(1).count(".") + 1 if m and len(text) < 120 and not text.endswith((".", ";", ",")) else None


def parse(data: bytes, file_type: str) -> Parsed:
    if file_type == "pdf":
        if get_settings().parser == "docling":
            return _docling(data)
        return _pdf(data)
    if file_type == "docx":
        return _docx(data)
    return _text(data)


# ------------------------------------------------------------------ PDF (PyMuPDF + OCR fallback)
def _pdf(data: bytes) -> Parsed:
    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise ParseError("The PDF could not be opened. It may be corrupted.") from None
    if doc.needs_pass:
        raise ParseError("The PDF is password protected. Upload an unlocked copy.")
    if doc.page_count > get_settings().max_pages:
        raise ParseError(f"The PDF has {doc.page_count} pages; the limit is {get_settings().max_pages}.")

    raw, sizes, edges = [], Counter(), Counter()
    for pg in doc:
        blocks = []
        for b in pg.get_text("dict")["blocks"]:
            spans = [s for ln in b.get("lines", []) for s in ln["spans"] if s["text"].strip()]
            text = clean(" ".join("".join(s["text"] for s in ln["spans"]) for ln in b.get("lines", [])))
            if not text:
                continue
            size = round(max(s["size"] for s in spans), 1)
            bold = all(s["flags"] & 16 or "bold" in s["font"].lower() for s in spans)
            for s in spans:
                sizes[round(s["size"], 1)] += len(s["text"])
            y0, y1 = b["bbox"][1], b["bbox"][3]
            edge = y1 < pg.rect.height * 0.09 or y0 > pg.rect.height * 0.91
            blocks.append((b["bbox"], text, size, bold, edge))
            if edge:
                edges[re.sub(r"\d+", "#", text)] += 1
        raw.append(blocks)

    body = sizes.most_common(1)[0][0] if sizes else 10
    n = doc.page_count
    pages, has_title = [], False
    heading_sizes = sorted({b[2] for bl in raw for b in bl if b[2] > body * 1.08}, reverse=True)
    for pg, blocks in zip(doc, raw):
        page = Page(pg.number + 1)
        # Running headers and footers repeat in the page margins.
        blocks = [b for b in blocks if not (b[4] and (edges[re.sub(r"\d+", "#", b[1])] >= max(2, n * 0.5)
                                                     or re.fullmatch(r"(page\s*)?\d+( of \d+)?", b[1], re.I)))]
        if sum(len(b[1]) for b in blocks) < 20 and (pg.get_images() or pg.get_drawings()):
            if not get_settings().ocr_enabled:
                raise ParseError(f"Page {page.number} is a scan and OCR is disabled.")
            page.blocks, page.ocr = _ocr(pg), True
            if page.blocks and not has_title and page.blocks[0].kind == "text" and len(page.blocks[0].text) < 120:
                page.blocks[0] = Block("heading", page.blocks[0].text, 0)
            has_title = True
            pages.append(page)
            continue
        tables = []
        try:
            for t in pg.find_tables().tables:
                rows = [[clean(c or "") for c in r] for r in t.extract()]
                rows = [r for r in rows if any(r)]
                if len(rows) >= 2 and len(rows[0]) >= 2:
                    tables.append((pymupdf.Rect(t.bbox), rows))
        except Exception as e:  # table detection is best effort; text extraction still runs
            log.warning("Table detection failed on page %s: %s", page.number, e)
        pending = sorted(tables, key=lambda t: t[0].y0)

        def flush(y):
            while pending and pending[0][0].y0 < y:
                _, rows = pending.pop(0)
                idx = len({b.table for b in page.blocks if b.table is not None})
                for r in rows[1:]:
                    page.blocks.append(Block("table_row", " | ".join(r), table=idx, header=rows[0], cells=r))

        for bbox, text, size, bold, _ in blocks:
            r = pymupdf.Rect(bbox)
            if any((r & t[0]).get_area() > 0.5 * r.get_area() for t in tables):
                continue
            flush(r.y0)
            lvl = None
            last = page.blocks[-1].text if page.blocks and page.blocks[-1].kind == "text" else ""
            # Captions are set like headings but do not start a section.
            caption = CAPTION.match(text) or (CAPTION.match(last) and len(last) < 400 and text.isupper())
            if not caption and len(text) < 140 and (size > body * 1.08 or bold):
                lvl = numbered_level(text)
                if lvl is None and not text.endswith((".", ";", ",")):
                    lvl = heading_sizes.index(size) if size in heading_sizes else len(heading_sizes)
                    lvl = 0 if lvl == 0 and not has_title else max(1, min(lvl, 4))
            if lvl is not None:
                has_title = has_title or lvl == 0
                page.blocks.append(Block("heading", text, lvl))
            else:
                page.blocks.append(Block("text", text))
        flush(float("inf"))
        pages.append(page)
    if not any(p.blocks for p in pages):
        raise ParseError("No readable text was found in this PDF.")
    return Parsed(pages, "pymupdf+tesseract" if any(p.ocr for p in pages) else "pymupdf")


def _ocr(pg) -> list[Block]:
    import pytesseract
    from PIL import Image

    img = Image.open(io.BytesIO(pg.get_pixmap(dpi=200).tobytes("png")))
    try:
        d = pytesseract.image_to_data(img, config="--psm 6", output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractNotFoundError:
        raise ParseError("This is a scanned document and Tesseract OCR is not installed.") from None
    from .metadata import KNOWN

    def is_label(s: str) -> bool:
        return any(s.lower().startswith(lab + " ") for lab, _ in KNOWN if len(lab) > 8) and not s.endswith(".")

    lines: dict[tuple, dict] = {}
    for i, w in enumerate(d["text"]):
        if not w.strip() or float(d["conf"][i]) < 30:
            continue
        k = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        ln = lines.setdefault(k, {"w": [], "top": d["top"][i], "bot": 0, "right": 0})
        ln["w"].append(w)
        ln["bot"] = max(ln["bot"], d["top"][i] + d["height"][i])
        ln["right"] = max(ln["right"], d["left"][i] + d["width"][i])
    out: list[Block] = []
    prev = None
    for ln in lines.values():
        # Table rules are read as stray pipes and dashes.
        text = clean(re.sub(r"[|\[\]{}_=~—]+", " ", " ".join(ln["w"])))
        if len(re.sub(r"\W", "", text)) < 3 or "SYNTHETIC DEMONSTRATION" in text or re.fullmatch(r"Page \d+", text):
            continue
        lvl = numbered_level(text)
        if lvl:
            out.append(Block("heading", text, lvl))
            prev = None
            continue
        # A line that nearly fills the measure continues into the next one.
        if (prev and prev["right"] > img.width * 0.72 and out and out[-1].kind == "text"
                and not is_label(out[-1].text) and not is_label(text)):
            out[-1].text += " " + text
        else:
            out.append(Block("text", text))
        prev = ln
    return out


# ------------------------------------------------------------------ Docling (optional)
def _docling(data: bytes) -> Parsed:
    try:
        from docling.datamodel.base_models import DocumentStream
        from docling.document_converter import DocumentConverter
    except ImportError:
        raise ParseError("PARSER=docling is set but docling is not installed (requirements-optional.txt).") from None
    doc = DocumentConverter().convert(DocumentStream(name="document.pdf", stream=io.BytesIO(data))).document
    pages: dict[int, Page] = {}
    tables: Counter = Counter()
    for item, _ in doc.iterate_items():
        prov = getattr(item, "prov", None)
        no = prov[0].page_no if prov else 1
        page = pages.setdefault(no, Page(no))
        label = str(getattr(item, "label", ""))
        if "table" in label and hasattr(item, "export_to_dataframe"):
            df = item.export_to_dataframe(doc=doc)
            hdr = [clean(str(c)) for c in df.columns]
            for row in df.itertuples(index=False):
                cells = [clean(str(c)) for c in row]
                page.blocks.append(Block("table_row", " | ".join(cells), table=tables[no], header=hdr, cells=cells))
            tables[no] += 1
        elif getattr(item, "text", "") and label not in ("page_header", "page_footer"):
            t = clean(item.text)
            if label == "title" or "section_header" in label:
                lvl = 0 if label == "title" else numbered_level(t) or getattr(item, "level", 1)
                page.blocks.append(Block("heading", t, lvl))
            else:
                page.blocks.append(Block("text", t))
    if not pages:
        raise ParseError("No readable text was found in this PDF.")
    return Parsed([pages[k] for k in sorted(pages)], "docling")


# ------------------------------------------------------------------ DOCX / text
def _docx(data: bytes) -> Parsed:
    from docx import Document as Docx
    from docx.table import Table

    try:
        doc = Docx(io.BytesIO(data))
    except Exception:
        raise ParseError("The DOCX file could not be opened.") from None
    page, t_idx = Page(1), 0
    for el in doc.iter_inner_content():
        if isinstance(el, Table):
            rows = [[clean(c.text) for c in r.cells] for r in el.rows]
            for r in rows[1:]:
                page.blocks.append(Block("table_row", " | ".join(r), table=t_idx, header=rows[0], cells=r))
            t_idx += 1
            continue
        text = clean(el.text)
        if not text:
            continue
        style = (el.style.name or "") if el.style else ""
        m = re.match(r"Heading (\d)", style)
        if style == "Title":
            page.blocks.append(Block("heading", text, 0))
        elif m:
            page.blocks.append(Block("heading", text, int(m.group(1))))
        else:
            page.blocks.append(Block("text", text))
    if not page.blocks:
        raise ParseError("The document contains no text.")
    return Parsed(_paginate(page.blocks), "python-docx")


def _text(data: bytes) -> Parsed:
    try:
        s = data.decode("utf-8")
    except UnicodeDecodeError:
        s = data.decode("latin-1")
    blocks = []
    for para in re.split(r"\n\s*\n|(?=^#{1,6} )", s, flags=re.M):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", para, re.M)
        if m and para.lstrip().startswith("#"):
            blocks.append(Block("heading", clean(m.group(2)), len(m.group(1)) - 1))
            para = para[m.end():]
        text = clean(para)
        if not text:
            continue
        lvl = numbered_level(text)
        blocks.append(Block("heading", text, lvl) if lvl else Block("text", text))
    if not blocks:
        raise ParseError("The file contains no text.")
    return Parsed(_paginate(blocks), "text")


def _paginate(blocks: list[Block], size: int = 3500) -> list[Page]:
    """Formats without fixed pages are split into stable logical pages for citation."""
    pages, n = [Page(1)], 0
    for b in blocks:
        if n > size and b.kind != "table_row":
            pages.append(Page(len(pages) + 1))
            n = 0
        pages[-1].blocks.append(b)
        n += len(b.text)
    return pages
