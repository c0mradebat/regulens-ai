import hashlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import documents, intelligence, platform, signals
from app.core.config import get_settings
from app.core.db import engine
from app.core.security import COOKIE, client_ip, limiter
from app.workers.queue import recover

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("regulens")


@asynccontextmanager
async def lifespan(_):
    recover()
    yield


app = FastAPI(title="REGULENS AI", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json",
              description="Enterprise Regulatory Intelligence & Decision Platform. Not a legal advisory service.")


@app.middleware("http")
async def guard(request: Request, call_next):
    s = get_settings()
    # Behind the frontend proxy every user shares an address, so sessions are limited separately.
    session = request.cookies.get(COOKIE) or request.headers.get("authorization") or ""
    key = f"api:{client_ip(request)}:{hashlib.sha256(session.encode()).hexdigest()[:12]}"
    if request.url.path.startswith("/api/") and not limiter.check(key, s.rate_limit_per_minute):
        return JSONResponse({"detail": "Too many requests. Wait a moment and try again."}, 429, {"Retry-After": "30"})
    # Reject oversized bodies before they are buffered.
    n = request.headers.get("content-length", "0")
    if n.isdigit() and int(n) > (s.max_upload_mb * 20 + 5) * 2**20:
        return JSONResponse({"detail": "The request is too large"}, 413)
    r = await call_next(request)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "same-origin")
    return r


app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Something went wrong on the server. Check the server log."}, 500)


for r in (platform.router, documents.router, signals.router, intelligence.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/api/health")
def health():
    with engine.connect() as c:
        c.execute(text("select 1"))
    return {"status": "ok"}
