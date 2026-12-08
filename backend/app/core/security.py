"""Authentication, roles, rate limiting, and SSRF-safe URL fetching."""
import ipaddress
import socket
import time
from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock
from urllib.parse import urljoin, urlsplit

import bcrypt
import httpx
import jwt
from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.models import User

from .config import get_settings
from .db import get_db, utcnow

COOKIE = "regulens_session"
ROLES = {"viewer": 0, "analyst": 1, "admin": 2}


def hash_password(p: str) -> str:
    return bcrypt.hashpw(p.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(p: str, h: str) -> bool:
    return bcrypt.checkpw(p.encode()[:72], h.encode())


def create_token(user: User) -> str:
    s = get_settings()
    exp = utcnow() + timedelta(minutes=s.access_token_minutes)
    return jwt.encode({"sub": user.id, "exp": exp}, s.secret_key, algorithm="HS256")


def current_user(
    authorization: str | None = Header(None),
    regulens_session: str | None = Cookie(None),
    db: Session = Depends(get_db),
) -> User:
    token = regulens_session
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    if not token:
        raise HTTPException(401, "Authentication required")
    try:
        sub = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])["sub"]
    except (jwt.PyJWTError, KeyError):
        raise HTTPException(401, "Session expired or invalid") from None
    user = db.get(User, sub)
    if not user or not user.active:
        raise HTTPException(401, "Account is not active")
    return user


def require(role: str):
    def dep(user: User = Depends(current_user)) -> User:
        if ROLES.get(user.role, -1) < ROLES[role]:
            raise HTTPException(403, f"This action requires the {role} role")
        return user

    return dep


class RateLimiter:
    """Sliding one-minute window, per process. Use a shared gateway limit when scaling out."""

    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = Lock()

    def check(self, key: str, limit: int) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and q[0] < now - 60:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            if len(self.hits) > 10_000:
                self.hits = defaultdict(deque, {k: v for k, v in self.hits.items() if v and v[-1] > now - 60})
            return True


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class UnsafeURL(ValueError):
    pass


def resolve_public(url: str) -> tuple[str, str]:
    """Return (hostname, ip). Every resolved address must be globally routable."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise UnsafeURL("Only https URLs can be imported")
    if parts.username or parts.password or parts.port not in (None, 443):
        raise UnsafeURL("URLs with credentials or custom ports are not allowed")
    try:
        infos = socket.getaddrinfo(parts.hostname, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise UnsafeURL("The host name could not be resolved") from None
    ips = {i[4][0] for i in infos}
    for ip in ips:
        addr = ipaddress.ip_address(ip)
        if not addr.is_global or addr.is_multicast:
            raise UnsafeURL("The URL resolves to a private or reserved address")
    return parts.hostname, sorted(ips, key=lambda i: ":" in i)[0]


def fetch_public_url(url: str, max_bytes: int, max_redirects: int = 4) -> tuple[bytes, str, str]:
    """Fetch with per-hop validation. The connection is pinned to the validated IP, which
    closes the DNS-rebinding window between the check and the request."""
    for _ in range(max_redirects + 1):
        host, ip = resolve_public(url)
        parts = urlsplit(url)
        netloc = f"[{ip}]" if ":" in ip else ip
        target = f"https://{netloc}{parts.path or '/'}" + (f"?{parts.query}" if parts.query else "")
        with httpx.Client(timeout=30, follow_redirects=False, trust_env=False) as c:
            with c.stream(
                "GET",
                target,
                headers={"Host": host, "User-Agent": get_settings().http_user_agent},
                extensions={"sni_hostname": host},
            ) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code >= 400:
                    raise UnsafeURL(f"The source returned HTTP {r.status_code}")
                body = bytearray()
                for part in r.iter_bytes():
                    body += part
                    if len(body) > max_bytes:
                        raise UnsafeURL("The file exceeds the size limit")
                return bytes(body), r.headers.get("content-type", ""), url
    raise UnsafeURL("Too many redirects")
