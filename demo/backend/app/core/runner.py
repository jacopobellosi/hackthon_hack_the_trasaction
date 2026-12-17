"""Scan runner. OWNER: backend agent. See docs/ARCHITECTURE.md.

``run_scan(url, iban)`` is an async generator of ``(event_name, payload)`` tuples,
where payload is a JSON-ready dict (see "SSE events" in ARCHITECTURE.md):

    scan.started -> check.started / check.completed (interleaved) -> scan.completed
    scan.error   (fatal, ends the stream: invalid URL, domain does not resolve)

Scheduling: a check starts as soon as every dependency in ``meta.depends_on``
has completed (whatever its status), so checks run in dependency waves without
a barrier between waves: a slow agentic check never delays unrelated checks.
Dependencies that are not registered are ignored (the check sees
``ctx.dep(...) is None`` and decides itself to skip). Dependency cycles are
broken by starting the remaining checks anyway.

Unreachable homepage: if the domain does not resolve in DNS the scan stops with
``scan.error``. If it resolves but the homepage cannot be fetched (timeout, TLS,
connection refused), every check still runs: ``ctx.homepage()`` returns None and
page-based checks skip/fail on their own, while domain, TLS and blacklist checks
still produce useful signals.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Settings, get_settings
from app.core import registry
from app.core.cache import CachedScan, ScanCache
from app.core.check import Check
from app.core.context import ScanContext, normalize_url
from app.core.models import Basis, CheckMeta, CheckResult, Kind, ScanStarted, ScanSummary, Status
from app.core.scoring import compute_score
from app.services.llm import LLMClient
from app.services.retry import RetryPolicy
from app.services.search import SearchClient

log = logging.getLogger(__name__)

Event = tuple[str, dict[str, Any]]

DNS_TIMEOUT_S = 5.0
_MAX_ERROR_LEN = 200


# -- helpers ------------------------------------------------------------------


async def resolve_host(host: str) -> bool:
    """True if ``host`` resolves in DNS. A DNS timeout counts as resolvable
    (we would rather run the scan than block it on a flaky resolver)."""
    loop = asyncio.get_running_loop()
    try:
        async with asyncio.timeout(DNS_TIMEOUT_S):
            await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        return True
    except socket.gaierror:
        return False
    except TimeoutError:
        log.warning("DNS lookup for %s timed out, scanning anyway", host)
        return True


def _short(exc: BaseException) -> str:
    msg = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
    text = f"{type(exc).__name__}: {msg}" if msg else type(exc).__name__
    return text if len(text) <= _MAX_ERROR_LEN else text[: _MAX_ERROR_LEN - 1] + "…"


def _timeout_for(check: Check, settings: Settings) -> float | None:
    """Deterministic: CHECK_TIMEOUT_S. Agentic: AGENTIC_CHECK_TIMEOUT_S, unset/0 = none."""
    if check.meta.kind == Kind.AGENTIC:
        return settings.agentic_check_timeout_s or None
    return settings.check_timeout_s or None


_BASES = ("observed", "inferred", "simulated", "missing")


def basis_for(meta: CheckMeta, result: CheckResult) -> Basis | None:
    """Observed / inferred / simulated / missing. None for not-applicable checks.

    A check can state it explicitly in ``data["basis"]``; otherwise deterministic checks
    are observed, agentic (LLM) checks inferred, and demo-data sources simulated.
    """
    if result.data.get("not_applicable"):
        return None
    if result.status in (Status.ERROR, Status.SKIPPED) or result.score is None:
        return "missing"
    explicit = result.data.get("basis")
    if explicit in _BASES:
        return explicit
    if result.data.get("source") == "mock" or result.data.get("simulated"):
        return "simulated"
    return "inferred" if meta.kind == Kind.AGENTIC else "observed"


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="seconds")


def _from_cache(cached: CachedScan | None, meta: CheckMeta) -> CheckResult | None:
    """An earlier real result for this check, marked with when it was observed."""
    raw = cached.result(meta.id) if cached else None
    if not raw or raw.get("status") in (Status.ERROR, Status.SKIPPED):
        return None
    try:
        old = CheckResult.model_validate(raw)
    except ValueError:
        return None
    when = old.cached_at or _iso(cached.saved_at)  # type: ignore[union-attr]
    return old.model_copy(update={
        "cached_at": when,
        "details": [f"Live check failed; showing the result observed on {when[:10]}."]
        + [d for d in old.details if not d.startswith("Live check failed;")],
    })


def _error(check: Check, summary: str) -> CheckResult:
    return CheckResult(id=check.meta.id, status=Status.ERROR, score=None, summary=summary)


async def execute_check(check: Check, ctx: ScanContext) -> CheckResult:
    """Run one check with its timeout. Never raises (except on cancellation)."""
    timeout_s = _timeout_for(check, ctx.settings)
    started = time.perf_counter()
    try:
        async with asyncio.timeout(timeout_s) as tm:
            result = await check.run(ctx)
        if not isinstance(result, CheckResult):
            raise TypeError(f"run() returned {type(result).__name__}, expected CheckResult")
        if result.id != check.meta.id:
            result = result.model_copy(update={"id": check.meta.id})
    except TimeoutError as e:
        if tm.expired():
            result = _error(check, f"Check timed out after {timeout_s:g}s.")
        else:
            log.exception("check %s raised", check.meta.id)
            result = _error(check, f"Check failed unexpectedly ({_short(e)}).")
    except asyncio.CancelledError:
        raise
    except Exception as e:
        log.exception("check %s raised", check.meta.id)
        result = _error(check, f"Check failed unexpectedly ({_short(e)}).")
    duration_ms = int((time.perf_counter() - started) * 1000)
    return result.model_copy(
        update={"duration_ms": duration_ms, "basis": basis_for(check.meta, result)}
    )


def new_scan_id() -> str:
    return uuid.uuid4().hex


def mask_iban(iban: str | None) -> str:
    """IT60X0542811101000000123456 -> IT60…3456 (never log a full IBAN)."""
    if not iban:
        return "-"
    compact = "".join(iban.split())
    return f"{compact[:4]}…{compact[-4:]}" if len(compact) > 8 else "…"


def _deps_ready(check: Check, done: set[str], known: set[str]) -> bool:
    return all(d in done or d not in known for d in check.meta.depends_on)


def _new_http(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(follow_redirects=True, timeout=settings.http_timeout_s)


def build_context(
    url: str, domain: str, iban: str | None, settings: Settings, http: httpx.AsyncClient
) -> ScanContext:
    return ScanContext(
        url=url,
        domain=domain,
        iban=iban,
        settings=settings,
        http=http,
        llm=LLMClient(
            http,
            settings.openrouter_api_key,
            settings.model_list,
            settings.openrouter_base_url,
            timeout=settings.llm_timeout_s,
            retry=RetryPolicy.from_settings(settings),
            max_concurrency=settings.llm_max_concurrency,
        ),
        search=SearchClient(
            http, settings.tavily_api_key, retry=RetryPolicy.from_settings(settings)
        ),
    )


# -- replay from cache --------------------------------------------------------


async def _replay(
    cached: CachedScan,
    checks: Sequence[Check],
    scan_id: str,
    url: str,
    domain: str,
    settings: Settings,
) -> AsyncIterator[Event]:
    """Stream a cached scan with the same events as a live one."""
    started = time.perf_counter()
    when = _iso(cached.saved_at)
    ordered: list[CheckResult] = []
    for check in checks:
        raw = cached.result(check.meta.id)
        yield "check.started", {"id": check.meta.id}
        await asyncio.sleep(settings.cache_replay_delay_s)
        try:
            result = CheckResult.model_validate(raw) if raw else None
        except ValueError:
            result = None
        if result is None:
            result = CheckResult(
                id=check.meta.id, status=Status.SKIPPED, score=None, basis="missing",
                summary="Not part of the earlier scan.",
            )
        ordered.append(result)
        yield "check.completed", result.model_dump(mode="json")
    breakdown = compute_score(ordered, [c.meta for c in checks])
    old_warnings = [w for w in cached.summary.get("warnings", []) if isinstance(w, str)]
    summary = ScanSummary(
        scan_id=scan_id,
        url=url,
        domain=domain,
        score=breakdown.score,
        grade=breakdown.grade,
        category_scores=breakdown.category_scores,
        caps_applied=breakdown.caps_applied,
        results=ordered,
        duration_ms=int((time.perf_counter() - started) * 1000),
        coverage=breakdown.coverage,
        warnings=[
            f"Results from the scan of {when[:16].replace('T', ' ')} UTC (cached); "
            "run a fresh scan to update."
        ]
        + [w for w in old_warnings if not w.startswith("Results from the scan of")]
        + [w for w in breakdown.warnings if w not in old_warnings],
        cached_at=when,
    )
    log.info("scan %s replayed from cache (%s): score=%s", scan_id, when, summary.score)
    yield "scan.completed", summary.model_dump(mode="json")


# -- the scan -----------------------------------------------------------------


async def run_scan(
    raw_url: str,
    iban: str | None = None,
    *,
    settings: Settings | None = None,
    checks: Sequence[Check] | None = None,
    http: httpx.AsyncClient | None = None,
    scan_id: str | None = None,
    cache: ScanCache | None = None,
    fresh: bool = False,
) -> AsyncIterator[Event]:
    """Run a full scan, yielding ``(event_name, json_ready_payload)`` tuples.

    ``checks`` defaults to ``registry.load_checks()``; ``http`` defaults to a new
    client owned (and closed) by the scan. Closing the generator early (client
    disconnect) cancels every running check.

    With a ``cache`` (and no IBAN), a recent scan of the same URL is replayed unless
    ``fresh``; checks that error reuse an earlier real result when one exists.
    """
    settings = settings or get_settings()
    scan_started = time.perf_counter()

    try:
        url, domain = normalize_url(raw_url or "")
    except ValueError:
        yield "scan.error", {"message": "Please enter a valid website URL, e.g. shop.example.it"}
        return

    if not await resolve_host(urlparse(url).hostname or domain):
        yield "scan.error", {
            "message": f"The domain {domain} does not resolve: the site does not exist or is "
            "offline."
        }
        return

    iban = (iban or "").strip() or None
    checks = tuple(registry.load_checks() if checks is None else checks)
    scan_id = scan_id or new_scan_id()
    log.info("scan %s started: %s (%d checks, iban=%s)", scan_id, url, len(checks),
             mask_iban(iban))

    yield "scan.started", ScanStarted(
        scan_id=scan_id,
        url=url,
        domain=domain,
        iban_provided=iban is not None,
        checks=[c.meta for c in checks],
    ).model_dump(mode="json")

    cache = cache if iban is None else None
    cached = cache.load(url) if cache else None
    if cache and not fresh and cache.fresh(cached):
        assert cached is not None
        async for event in _replay(cached, checks, scan_id, url, domain, settings):
            yield event
        return

    owns_http = http is None
    client = http or _new_http(settings)
    ctx = build_context(url, domain, iban, settings, client)
    running: dict[asyncio.Task[CheckResult], Check] = {}
    # Warm the page cache right away; checks awaiting ctx.homepage() share this fetch.
    prefetch = asyncio.create_task(ctx.homepage()) if checks else None
    try:
        known = {c.meta.id for c in checks}
        pending: list[Check] = list(checks)
        done: set[str] = set()
        ordered: list[CheckResult] = []
        warnings: list[str] = []
        reused: list[str] = []

        while pending or running:
            ready = [c for c in pending if _deps_ready(c, done, known)]
            if not ready and not running:  # dependency cycle: start what is left
                log.warning("dependency cycle among %s", [c.meta.id for c in pending])
                ready = list(pending)
            for check in ready:
                pending.remove(check)
                running[asyncio.create_task(execute_check(check, ctx))] = check
                yield "check.started", {"id": check.meta.id}

            finished, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            for task in sorted(finished, key=lambda t: running[t].meta.id):
                check = running.pop(task)
                result = task.result()
                if result.status == Status.ERROR and (old := _from_cache(cached, check.meta)):
                    log.info("scan %s: %s failed live, reusing result from %s", scan_id,
                             check.meta.id, old.cached_at)
                    result = old.model_copy(update={"duration_ms": result.duration_ms})
                    reused.append(check.meta.name)
                ctx.results[check.meta.id] = result
                done.add(check.meta.id)
                ordered.append(result)
                log.info("scan %s: %s -> %s (%s, %d ms)", scan_id, result.id, result.status,
                         result.score, result.duration_ms)
                yield "check.completed", result.model_dump(mode="json")

        if (
            prefetch is not None
            and prefetch.done()
            and not prefetch.cancelled()
            and prefetch.exception() is None
            and prefetch.result() is None
        ):
            log.warning("scan %s: homepage %s was unreachable", scan_id, url)
            warnings.append(
                "The merchant's homepage could not be loaded, so checks that read the site "
                "were skipped. The score relies on domain, registry and blacklist checks only."
            )

        if reused:
            warnings.append(
                f"{len(reused)} check(s) failed live and show an earlier result instead: "
                f"{', '.join(reused)}."
            )
        breakdown = compute_score(ordered, [c.meta for c in checks])
        summary = ScanSummary(
            scan_id=scan_id,
            url=url,
            domain=domain,
            score=breakdown.score,
            grade=breakdown.grade,
            category_scores=breakdown.category_scores,
            caps_applied=breakdown.caps_applied,
            results=ordered,
            duration_ms=int((time.perf_counter() - scan_started) * 1000),
            coverage=breakdown.coverage,
            warnings=warnings + breakdown.warnings,
        )
        log.info("scan %s completed: score=%s grade=%s coverage=%.0f%% in %d ms", scan_id,
                 summary.score, summary.grade, summary.coverage * 100, summary.duration_ms)
        payload = summary.model_dump(mode="json")
        if cache:
            cache.save(url, payload)
        yield "scan.completed", payload
    finally:
        tasks = list(running)
        if prefetch is not None:
            tasks.append(prefetch)
        for t in tasks:
            t.cancel()
        if running:
            log.info("scan %s aborted, cancelled %d running check(s)", scan_id, len(running))
        # Suppress BaseException: under a cancelled anyio scope (client disconnect)
        # these awaits may be re-cancelled; the original exception still propagates.
        with contextlib.suppress(BaseException):
            await asyncio.gather(*tasks, return_exceptions=True)
        if owns_http:
            with contextlib.suppress(BaseException):
                await asyncio.shield(client.aclose())
