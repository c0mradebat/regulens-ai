"""Connectors to official sources. Records keep their URL, authority and retrieval time. A failed sync is shown as failed."""
import re
import time
from datetime import date

import httpx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import session_scope, utcnow
from app.core.security import fetch_public_url
from app.models import DataSource, SourceRecord

from .service import IngestError, ingest

CATALOG = {
    "epa_echo": ("EPA ECHO", "Facility, permit and compliance context from EPA's Clean Water Act services. Not a repository of state permit PDFs.",
                 {"state": "DE", "limit": 50}),
    "federal_register": ("Federal Register", "Federal rules and notices published by the Environmental Protection Agency.",
                         {"term": "air permit", "limit": 20}),
    "sec_edgar": ("SEC EDGAR", "Optional company filing context. The SEC asks automated clients to identify a contact, so this stays off until SEC_USER_AGENT is set.",
                  {"cik": "", "limit": 20}),
    "manual": ("Manual imports", "Permits and filings uploaded by analysts.", {}),
    "public_url": ("Public document URL", "Import one public document over HTTPS.", {}),
}


def _get(url: str, params=None, ua: str | None = None) -> dict:
    for attempt in range(3):
        r = httpx.get(url, params=params, timeout=45, headers={"User-Agent": ua or get_settings().http_user_agent}, follow_redirects=True)
        if r.status_code in (429, 502, 503) and attempt < 2:
            time.sleep(2 * (attempt + 1))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("unreachable")


def federal_register(cfg) -> list[dict]:
    d = _get("https://www.federalregister.gov/api/v1/documents.json", [
        ("conditions[agencies][]", "environmental-protection-agency"), ("conditions[term]", cfg.get("term") or "permit"),
        ("per_page", min(int(cfg.get("limit", 20)), 100)), ("order", "newest"),
        *[("fields[]", f) for f in ("document_number", "title", "abstract", "type", "publication_date", "effective_on", "html_url", "pdf_url")]])
    return [{"identifier": r["document_number"], "title": r["title"], "summary": r.get("abstract"),
             "authority": "U.S. Environmental Protection Agency", "url": r["html_url"], "publication_date": r["publication_date"],
             "attribution": "Federal Register API (federalregister.gov)", "payload": r} for r in d.get("results", [])]


def epa_echo(cfg) -> list[dict]:
    state = str(cfg.get("state", "DE")).upper()
    if not re.fullmatch(r"[A-Z]{2}", state):
        raise IngestError("State must be a two-letter code")
    base = "https://echodata.epa.gov/echo/cwa_rest_services"
    q = _get(f"{base}.get_facilities", {"output": "JSON", "p_st": state, "p_act": "Y", "p_maj": "Y"})["Results"]
    if "QueryID" not in q:
        raise RuntimeError(str(q.get("Error") or "ECHO did not return a query id")[:200])
    res = _get(f"{base}.get_qid", {"qid": q["QueryID"], "output": "JSON", "responseset": min(int(cfg.get("limit", 50)), 100)})["Results"]
    out = []
    for f in res.get("Facilities", []):
        sid = f.get("SourceID")
        if sid:
            out.append({"identifier": sid, "title": f.get("CWPName") or sid,
                        "summary": ", ".join(x for x in (f.get("CWPStreet"), f.get("CWPCity"), f.get("CWPState")) if x),
                        "authority": "U.S. Environmental Protection Agency", "url": f"https://echo.epa.gov/detailed-facility-report?fid={sid}",
                        "publication_date": None, "attribution": "EPA Enforcement and Compliance History Online (ECHO)",
                        "payload": {k: v for k, v in f.items() if v}})
    return out


def sec_edgar(cfg) -> list[dict]:
    ua = get_settings().sec_user_agent
    if not ua:
        raise IngestError("Set SEC_USER_AGENT to a contact you are willing to share with the SEC, then sync again.")
    cik = re.sub(r"\D", "", str(cfg.get("cik", "")))
    if not cik:
        raise IngestError("Enter the company's CIK number.")
    d = _get(f"https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json", ua=ua)
    r = d["filings"]["recent"]
    return [{"identifier": r["accessionNumber"][i], "title": f"{d['name']}: {r['form'][i]}", "summary": r["primaryDocDescription"][i],
             "authority": "U.S. Securities and Exchange Commission", "publication_date": r["filingDate"][i],
             "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{r['accessionNumber'][i].replace('-', '')}/{r['primaryDocument'][i]}",
             "attribution": "SEC EDGAR", "payload": {"form": r["form"][i]}}
            for i in range(min(len(r["form"]), int(cfg.get("limit", 20))))]


FETCHERS = {"federal_register": federal_register, "epa_echo": epa_echo, "sec_edgar": sec_edgar}


def ensure_sources(db, ws: str):
    have = set(db.scalars(select(DataSource.kind).where(DataSource.workspace_id == ws)))
    for kind, (name, desc, cfg) in CATALOG.items():
        if kind not in have:
            db.add(DataSource(workspace_id=ws, kind=kind, name=name, description=desc, config=cfg,
                              status="ready" if kind not in FETCHERS else "never_synced"))
    db.flush()


def sync_source(source_id: str) -> int:
    with session_scope() as db:
        src = db.get(DataSource, source_id)
        kind, cfg, ws = src.kind, src.config, src.workspace_id
    if kind not in FETCHERS:
        raise IngestError("This source does not support synchronization")
    try:
        records = FETCHERS[kind](cfg)
    except httpx.HTTPStatusError as e:
        raise RuntimeError(f"The source returned HTTP {e.response.status_code}") from None
    except httpx.HTTPError as e:
        raise RuntimeError(f"The source could not be reached ({type(e).__name__})") from None
    with session_scope() as db:
        have = {r.identifier: r for r in db.scalars(select(SourceRecord).where(SourceRecord.source_id == source_id))}
        for r in {r["identifier"]: r for r in records}.values():
            pd = r.pop("publication_date")
            row = have.get(r["identifier"]) or SourceRecord(workspace_id=ws, source_id=source_id)
            for k, v in r.items():
                setattr(row, k, v)
            row.publication_date, row.retrieved_at = (date.fromisoformat(pd) if pd else None), utcnow()
            db.add(row)
        db.flush()
        src = db.get(DataSource, source_id)
        src.status, src.last_error, src.last_synced_at = "ok", None, utcnow()
        src.records_retrieved = db.scalar(select(func.count()).select_from(SourceRecord).where(SourceRecord.source_id == source_id))
    return len(records)


def import_record(db, rec: SourceRecord):
    """Download the official PDF behind a Federal Register record."""
    url = rec.payload.get("pdf_url")
    if not url:
        raise IngestError("This record has no importable document")
    data, _, final = fetch_public_url(url, get_settings().max_upload_mb * 2**20)
    res = ingest(db, rec.workspace_id, f"{rec.identifier}.pdf", data, origin="official", source_url=rec.url or final,
                 source_identifier=rec.identifier, retrieved_at=utcnow(), meta={"source": {
                     "title": rec.title, "agency": rec.authority, "jurisdiction": "United States (federal)",
                     "document_type": f"Federal Register {rec.payload.get('type') or 'document'}",
                     "publication_date": rec.publication_date.isoformat() if rec.publication_date else None}, "attribution": rec.attribution})
    rec.document_id = res.document.id
    return res
