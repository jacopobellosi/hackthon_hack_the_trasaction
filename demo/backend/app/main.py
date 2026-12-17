"""FastAPI app. OWNER: backend agent. Endpoints and SSE events: docs/ARCHITECTURE.md.

Run:  uv run uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from schwifty import IBAN
from schwifty.exceptions import SchwiftyException
from sse_starlette.sse import EventSourceResponse

from app import agent
from app.config import get_settings
from app.core import cache as scan_cache_mod
from app.core import registry
from app.core.context import normalize_url
from app.core.models import CheckMeta, ScanCreate, ScanCreated
from app.core.runner import mask_iban, new_scan_id, run_scan

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("app")

settings = get_settings()

SCAN_TTL_S = 300.0  # a created scan must be opened within 5 minutes
MAX_PENDING_SCANS = 1000


# -- in-memory store of created (not yet streamed) scans -------------------------


@dataclass
class PendingScan:
    url: str
    iban: str | None
    created_at: float
    fresh: bool = False


class ScanStore:
    """Created scans waiting for their SSE stream. One-shot, expiring, in memory."""

    def __init__(self, ttl_s: float = SCAN_TTL_S, clock: Callable[[], float] = time.monotonic):
        self.ttl_s = ttl_s
        self.clock = clock
        self._scans: dict[str, PendingScan] = {}

    def __len__(self) -> int:
        return len(self._scans)

    def _purge(self) -> None:
        now = self.clock()
        for sid in [s for s, p in self._scans.items() if now - p.created_at > self.ttl_s]:
            del self._scans[sid]

    def create(self, url: str, iban: str | None, fresh: bool = False) -> str:
        self._purge()
        while len(self._scans) >= MAX_PENDING_SCANS:  # drop the oldest
            del self._scans[next(iter(self._scans))]
        scan_id = new_scan_id()
        self._scans[scan_id] = PendingScan(url=url, iban=iban, created_at=self.clock(), fresh=fresh)
        return scan_id

    def take(self, scan_id: str) -> PendingScan | None:
        """Remove and return the scan (None if unknown, expired or already taken)."""
        self._purge()
        return self._scans.pop(scan_id, None)


store = ScanStore()


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    checks = registry.load_checks()
    log.info("loaded %d check(s): %s", len(checks), ", ".join(c.meta.id for c in checks) or "-")
    yield
    await agent.jobs.shutdown()


app = FastAPI(
    title="KYM - Know Your Merchant",
    description="Merchant reputation scanner (Hack The Transaction 2026).",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(agent.router)  # /agent, /robots.txt, /llms.txt (see app/agent.py)


@app.exception_handler(RequestValidationError)
async def _bad_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Malformed bodies get the same 400 {detail: str} shape as our own validation.
    The submitted values (possibly an IBAN) are never echoed back or logged."""
    fields = sorted({str(e.get("loc", ["?"])[-1]) for e in exc.errors()})
    return JSONResponse(
        status_code=400, content={"detail": f"Invalid request: check {', '.join(fields)}."}
    )


DEMO_SHOPS = Path(__file__).resolve().parent / "data" / "demo_shops"


@app.get("/demo-shops/{name}", response_class=HTMLResponse, include_in_schema=False)
async def demo_shop(name: str) -> HTMLResponse:
    """Fictional shop pages to scan live in a demo (e.g. hidden-injection, clean)."""
    path = DEMO_SHOPS / f"{name}.html"
    if not name.replace("-", "").isalnum() or not path.is_file():
        return HTMLResponse("Not found", status_code=404)
    return HTMLResponse(path.read_text(encoding="utf-8"))


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/checks", response_model=list[CheckMeta])
async def list_checks() -> list[CheckMeta]:
    return [c.meta for c in registry.load_checks()]


def _bad(detail: str) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": detail})


@app.post("/api/scans", status_code=201, response_model=ScanCreated,
          responses={400: {"description": "Invalid URL or IBAN"}})
async def create_scan(body: ScanCreate) -> ScanCreated | JSONResponse:
    """Register a scan. It starts when GET /api/scans/{scan_id}/events is opened.
    The IBAN only travels in this body, never in a URL."""
    try:
        url, _domain = normalize_url(body.url or "")
    except ValueError:
        return _bad("Please enter a valid website URL, e.g. shop.example.it")
    iban: str | None = None
    if body.iban and body.iban.strip():
        try:
            iban = IBAN(body.iban).compact
        except (SchwiftyException, ValueError):
            return _bad("The IBAN is not valid: check the country code, length and check digits.")
    scan_id = store.create(url, iban, fresh=body.fresh)
    log.info("scan %s created: %s (iban %s)", scan_id, url, mask_iban(iban))
    return ScanCreated(scan_id=scan_id)


@app.get("/api/scans/{scan_id}/events", response_model=None,
         responses={404: {"description": "Unknown, expired or already started"}})
async def scan_events(scan_id: str) -> EventSourceResponse | JSONResponse:
    """SSE stream of a created scan. One-shot: a second request gets 404."""
    pending = store.take(scan_id)
    if pending is None:
        return JSONResponse(
            status_code=404, content={"detail": "Scan not found, expired or already started."}
        )

    async def events() -> AsyncIterator[dict[str, str]]:
        # aclosing: on client disconnect the stream task is cancelled and the
        # runner's cleanup cancels every check still running.
        async with contextlib.aclosing(
            run_scan(pending.url, pending.iban, settings=settings, scan_id=scan_id,
                     cache=scan_cache_mod.default_cache(), fresh=pending.fresh)
        ) as stream:
            async for name, payload in stream:
                yield {"event": name, "data": json.dumps(payload, ensure_ascii=False)}

    return EventSourceResponse(events())
