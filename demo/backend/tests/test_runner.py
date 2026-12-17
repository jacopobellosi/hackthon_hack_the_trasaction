"""Scan runner: dependency scheduling, timeouts, errors, events. No live network."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx

from app.config import Settings
from app.core import runner
from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Kind, Status

UNRESOLVABLE = "does-not-exist.example.com"
REAL_RESOLVE_HOST = runner.resolve_host


def make_check(
    id: str,
    *,
    score: int | None = 80,
    status: Status = Status.PASS,
    cap: int | None = None,
    depends_on: tuple[str, ...] = (),
    kind: Kind = Kind.DETERMINISTIC,
    category: Category = Category.DOMAIN,
    weight: float = 1.0,
    delay: float = 0.0,
    raises: BaseException | None = None,
    returns: Any = None,
    trace: list[tuple[str, str]] | None = None,
    use_homepage: bool = False,
) -> Check:
    """A fake check: sleeps `delay`, then returns/raises. Records start/end in `trace`."""

    class Fake(Check):
        meta = CheckMeta(id=id, name=id.title(), description=f"Fake {id}", category=category,
                         kind=kind, weight=weight, depends_on=list(depends_on))
        cancelled = False
        seen_ctx: ScanContext | None = None

        async def run(self, ctx: ScanContext) -> CheckResult:
            type(self).seen_ctx = ctx
            if trace is not None:
                trace.append(("start", id))
            try:
                await asyncio.sleep(delay)
            except asyncio.CancelledError:
                type(self).cancelled = True
                raise
            if trace is not None:
                trace.append(("end", id))
            data: dict[str, Any] = {"deps": {d: ctx.dep(d) is not None for d in depends_on}}
            if use_homepage:
                page = await ctx.homepage()
                data["homepage_status"] = page.status if page else None
            if raises is not None:
                raise raises
            if returns is not None:
                return returns
            return self.result(status, score, f"{id} summary", cap=cap, data=data)

    return Fake()


def fast_settings(**kw: Any) -> Settings:
    base = {"check_timeout_s": 0.3, "agentic_check_timeout_s": 1.0, "http_timeout_s": 2.0}
    return Settings(_env_file=None, **(base | kw))


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> Iterator[respx.MockRouter]:
    """Fake DNS and mock every HTTP request (unmatched requests raise)."""

    async def fake_resolve(host: str) -> bool:
        return host != UNRESOLVABLE

    monkeypatch.setattr(runner, "resolve_host", fake_resolve)
    with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=r"https?://(www\.)?shop\.example\.it/.*").mock(
            return_value=httpx.Response(200, html="<html><body>Shop</body></html>")
        )
        yield router


async def collect(*args: Any, **kw: Any) -> list[tuple[str, dict[str, Any]]]:
    kw.setdefault("settings", fast_settings())
    return [ev async for ev in runner.run_scan(*args, **kw)]


def names(events: list[tuple[str, dict[str, Any]]]) -> list[str]:
    return [n for n, _ in events]


def completed(events: list[tuple[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    return {p["id"]: p for n, p in events if n == "check.completed"}


# -- fatal errors -------------------------------------------------------------


@pytest.mark.parametrize("url", ["", "   ", "not a url", "ftp://shop.example.it", "localhost"])
async def test_invalid_url_gives_scan_error_only(url: str) -> None:
    events = await collect(url, checks=[make_check("a")])
    assert names(events) == ["scan.error"]
    assert "valid website URL" in events[0][1]["message"]


async def test_unresolvable_domain_gives_scan_error() -> None:
    events = await collect(UNRESOLVABLE, checks=[make_check("a")])
    assert names(events) == ["scan.error"]
    assert "does not resolve" in events[0][1]["message"]


# -- happy path & event order -------------------------------------------------


async def test_no_checks_still_completes_with_unknown_grade() -> None:
    events = await collect("shop.example.it", checks=[])
    assert names(events) == ["scan.started", "scan.completed"]
    started, summary = events[0][1], events[1][1]
    assert started["url"] == "https://shop.example.it/"
    assert started["domain"] == "shop.example.it"
    assert started["checks"] == []
    assert summary["score"] is None
    assert summary["grade"] == "unknown"
    assert summary["results"] == []
    assert summary["scan_id"] == started["scan_id"]
    assert set(summary["category_scores"]) == {c.value for c in Category}


async def test_event_order_and_summary() -> None:
    checks = [
        make_check("a", score=100, weight=2, delay=0.02),
        make_check("b", score=40, category=Category.IDENTITY, cap=55),
        make_check("c", status=Status.SKIPPED, score=None),
    ]
    events = await collect("https://www.shop.example.it/path?q=1", checks=checks)
    ev_names = names(events)
    assert ev_names[0] == "scan.started" and ev_names[-1] == "scan.completed"
    assert ev_names.count("check.started") == ev_names.count("check.completed") == 3
    for c in ("a", "b", "c"):
        start = events.index(("check.started", {"id": c}))
        end = next(i for i, (n, p) in enumerate(events) if n == "check.completed" and p["id"] == c)
        assert start < end

    started = events[0][1]
    assert started["url"] == "https://www.shop.example.it/path?q=1"
    assert started["domain"] == "shop.example.it"
    assert [m["id"] for m in started["checks"]] == ["a", "b", "c"]
    assert started["iban_provided"] is False

    summary = events[-1][1]
    assert summary["score"] == 55  # round((200 + 40) / 3) = 80, capped at 55
    assert summary["grade"] == "caution"
    assert summary["caps_applied"] == [{"check_id": "b", "cap": 55, "reason": "b summary"}]
    assert summary["category_scores"]["domain"] == 100
    assert summary["category_scores"]["identity"] == 40
    assert {r["id"] for r in summary["results"]} == {"a", "b", "c"}
    assert summary["duration_ms"] >= 0
    # results are in completion order: a has a delay, so it finishes last
    assert summary["results"][-1]["id"] == "a"


async def test_iban_is_passed_and_blank_iban_ignored() -> None:
    check = make_check("a")
    events = await collect("shop.example.it", " IT60X0542811101000000123456 ", checks=[check])
    assert events[0][1]["iban_provided"] is True
    assert type(check).seen_ctx.iban == "IT60X0542811101000000123456"

    events = await collect("shop.example.it", "   ", checks=[make_check("b")])
    assert events[0][1]["iban_provided"] is False


async def test_duration_is_measured() -> None:
    events = await collect("shop.example.it", checks=[make_check("a", delay=0.05)])
    assert completed(events)["a"]["duration_ms"] >= 40


# -- dependency scheduling ------------------------------------------------------


async def test_dependencies_run_after_their_deps_without_wave_barrier() -> None:
    trace: list[tuple[str, str]] = []
    checks = [
        make_check("d", depends_on=("b",), trace=trace),
        make_check("b", depends_on=("a",), trace=trace),
        make_check("a", delay=0.02, trace=trace),
        make_check("slow", delay=0.2, trace=trace),
    ]
    events = await collect("shop.example.it", checks=checks)
    assert trace.index(("end", "a")) < trace.index(("start", "b"))
    assert trace.index(("end", "b")) < trace.index(("start", "d"))
    # b and d do not wait for the unrelated slow check
    assert trace.index(("end", "d")) < trace.index(("end", "slow"))
    res = completed(events)
    assert res["b"]["data"]["deps"] == {"a": True}
    assert res["d"]["data"]["deps"] == {"b": True}
    # check.started for b is only emitted once a completed
    i_a_done = next(i for i, (n, p) in enumerate(events) if n == "check.completed" and p["id"] == "a")
    assert events.index(("check.started", {"id": "b"})) > i_a_done


async def test_independent_checks_run_concurrently() -> None:
    checks = [make_check(f"c{i}", delay=0.15) for i in range(5)]
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    events = await collect("shop.example.it", checks=checks)
    assert loop.time() - t0 < 0.5
    assert len(completed(events)) == 5


async def test_dependent_still_runs_when_dep_failed_or_missing() -> None:
    checks = [
        make_check("a", raises=RuntimeError("boom")),
        make_check("b", depends_on=("a",)),
        make_check("c", depends_on=("not_registered",)),
    ]
    res = completed(await collect("shop.example.it", checks=checks))
    assert res["a"]["status"] == "error"
    assert res["b"]["status"] == "pass" and res["b"]["data"]["deps"] == {"a": True}
    assert res["c"]["status"] == "pass" and res["c"]["data"]["deps"] == {"not_registered": False}


async def test_dependency_cycle_does_not_hang() -> None:
    checks = [make_check("x", depends_on=("y",)), make_check("y", depends_on=("x",)),
              make_check("z")]
    events = await asyncio.wait_for(collect("shop.example.it", checks=checks), timeout=2)
    assert set(completed(events)) == {"x", "y", "z"}
    assert names(events)[-1] == "scan.completed"


# -- timeouts and errors --------------------------------------------------------


async def test_timeout_uses_kind_specific_limit() -> None:
    checks = [
        make_check("det_slow", delay=0.6),  # check_timeout_s = 0.3
        make_check("agentic_ok", delay=0.6, kind=Kind.AGENTIC),  # agentic timeout = 1.0
        make_check("agentic_slow", delay=3, kind=Kind.AGENTIC),
    ]
    res = completed(await collect("shop.example.it", checks=checks))
    assert res["det_slow"]["status"] == "error"
    assert res["det_slow"]["summary"] == "Check timed out after 0.3s."
    assert res["det_slow"]["score"] is None
    assert 250 <= res["det_slow"]["duration_ms"] < 600
    assert res["agentic_ok"]["status"] == "pass"
    assert res["agentic_slow"]["summary"] == "Check timed out after 1s."


async def test_exceptions_become_error_results() -> None:
    checks = [
        make_check("boom", raises=ValueError("bad thing\nwith traceback-ish second line")),
        make_check("own_timeout", raises=TimeoutError("upstream timed out")),
        make_check("wrong_type", returns={"not": "a result"}),
        make_check("fine", score=70),
    ]
    events = await collect("shop.example.it", checks=checks)
    res = completed(events)
    assert res["boom"]["status"] == "error"
    assert res["boom"]["summary"] == "Check failed unexpectedly (ValueError: bad thing)."
    assert res["own_timeout"]["status"] == "error"
    assert "TimeoutError: upstream timed out" in res["own_timeout"]["summary"]
    assert res["wrong_type"]["status"] == "error"
    assert "TypeError" in res["wrong_type"]["summary"]
    assert res["fine"]["status"] == "pass"
    assert events[-1][1]["score"] == 70  # errors are left out of the score


async def test_result_id_is_forced_to_meta_id() -> None:
    wrong = CheckResult(id="someone_else", status=Status.PASS, score=90, summary="ok")
    res = completed(await collect("shop.example.it", checks=[make_check("mine", returns=wrong)]))
    assert res["mine"]["score"] == 90


# -- context & lifecycle --------------------------------------------------------


async def test_homepage_is_fetched_once_and_shared(offline: respx.MockRouter) -> None:
    checks = [make_check(f"p{i}", use_homepage=True) for i in range(4)]
    res = completed(await collect("shop.example.it", checks=checks))
    assert all(r["data"]["homepage_status"] == 200 for r in res.values())
    assert offline.calls.call_count == 1


async def test_unreachable_homepage_still_runs_checks(offline: respx.MockRouter) -> None:
    offline.routes.clear()
    offline.get(url__regex=r".*").mock(side_effect=httpx.ConnectError("refused"))
    checks = [make_check("page", use_homepage=True), make_check("domain_only", score=60)]
    events = await collect("shop.example.it", checks=checks)
    res = completed(events)
    assert res["page"]["data"]["homepage_status"] is None
    assert res["domain_only"]["status"] == "pass"
    assert names(events)[-1] == "scan.completed"
    assert events[-1][1]["score"] == 68  # risk-weighted (80, 60): 60 weighs more
    assert "homepage could not be loaded" in events[-1][1]["warnings"][0]


async def test_closing_the_stream_cancels_running_checks() -> None:
    slow = make_check("slow", delay=5)
    gen = runner.run_scan("shop.example.it", checks=[slow, make_check("fast")],
                          settings=fast_settings(check_timeout_s=10))
    seen = []
    async for name, payload in gen:
        seen.append((name, payload))
        if name == "check.completed":  # "fast" finished, "slow" still running
            break
    await gen.aclose()
    assert type(slow).cancelled is True
    assert "scan.completed" not in names(seen)


async def test_uses_registry_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import registry

    monkeypatch.setattr(registry, "load_checks", lambda: (make_check("from_registry"),))
    events = await collect("shop.example.it")
    assert [m["id"] for m in events[0][1]["checks"]] == ["from_registry"]
    assert "from_registry" in completed(events)


async def test_resolve_host(monkeypatch: pytest.MonkeyPatch) -> None:
    loop = asyncio.get_running_loop()

    async def gai_fail(*a: Any, **k: Any) -> Any:
        raise socket.gaierror(socket.EAI_NONAME, "nodename nor servname provided")

    async def gai_ok(*a: Any, **k: Any) -> Any:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", 0))]

    async def gai_hang(*a: Any, **k: Any) -> Any:
        await asyncio.sleep(10)

    monkeypatch.setattr(loop, "getaddrinfo", gai_fail)
    assert await REAL_RESOLVE_HOST("nope.invalid") is False
    monkeypatch.setattr(loop, "getaddrinfo", gai_ok)
    assert await REAL_RESOLVE_HOST("shop.example.it") is True
    monkeypatch.setattr(loop, "getaddrinfo", gai_hang)
    monkeypatch.setattr(runner, "DNS_TIMEOUT_S", 0.05)
    assert await REAL_RESOLVE_HOST("slow-dns.example.it") is True  # timeout -> scan anyway


async def test_agentic_checks_have_no_timeout_by_default() -> None:
    settings = fast_settings(check_timeout_s=0.05, agentic_check_timeout_s=None)
    checks = [make_check("agent", delay=0.2, kind=Kind.AGENTIC), make_check("det", delay=0.2)]
    res = completed(await collect("shop.example.it", checks=checks, settings=settings))
    assert res["agent"]["status"] == "pass"
    assert res["det"]["status"] == "error"
    # 0 also means "no timeout"
    settings = fast_settings(agentic_check_timeout_s=0)
    res = completed(await collect("shop.example.it", settings=settings,
                                  checks=[make_check("agent", delay=0.2, kind=Kind.AGENTIC)]))
    assert res["agent"]["status"] == "pass"


def test_settings_empty_agentic_timeout_means_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTIC_CHECK_TIMEOUT_S", "")
    assert Settings(_env_file=None).agentic_check_timeout_s is None
    monkeypatch.setenv("AGENTIC_CHECK_TIMEOUT_S", "120")
    assert Settings(_env_file=None).agentic_check_timeout_s == 120


async def test_summary_has_coverage_and_low_coverage_warning() -> None:
    checks = [
        make_check("good", score=95),
        make_check("nokey", status=Status.SKIPPED, score=None, weight=3),
    ]
    summary = (await collect("shop.example.it", checks=checks))[-1][1]
    assert summary["coverage"] == 0.25
    assert summary["score"] == 95 and summary["grade"] == "caution"
    assert summary["warnings"] == [
        "Only 25% of the checks could be completed, so KYM will not rate this shop as trusted."
    ]


async def test_unreachable_homepage_adds_warning(offline: respx.MockRouter) -> None:
    offline.routes.clear()
    offline.get(url__regex=r".*").mock(side_effect=httpx.ConnectError("refused"))
    summary = (await collect("shop.example.it",
                             checks=[make_check("p", use_homepage=True)]))[-1][1]
    assert any("homepage could not be loaded" in w for w in summary["warnings"])


async def test_given_scan_id_is_used() -> None:
    events = await collect("shop.example.it", checks=[], scan_id="abc123")
    assert events[0][1]["scan_id"] == events[-1][1]["scan_id"] == "abc123"


def test_mask_iban() -> None:
    assert runner.mask_iban("IT60X0542811101000000123456") == "IT60…3456"
    assert runner.mask_iban("IT60 X054 2811 1010 0000 0123 456") == "IT60…3456"
    assert runner.mask_iban(None) == "-"
    assert runner.mask_iban("SHORT") == "…"


async def test_context_clients_get_retry_policy_and_llm_timeout() -> None:
    check = make_check("a")
    settings = fast_settings(retry_attempts=5, retry_backoff_s=0.5, llm_timeout_s=42)
    await collect("shop.example.it", checks=[check], settings=settings)
    ctx = type(check).seen_ctx
    assert ctx.llm._retry.attempts == 5 and ctx.llm._retry.backoff_s == 0.5
    assert ctx.llm._timeout == 42
    assert ctx.search._retry.attempts == 5


# -- evidence basis -----------------------------------------------------------


async def test_basis_labels() -> None:
    checks = [
        make_check("det", score=90),
        make_check("llm", score=70, kind=Kind.AGENTIC),
        make_check("err", raises=RuntimeError("boom")),
        make_check("skip", score=None, status=Status.SKIPPED),
    ]
    done = completed(await collect("shop.example.it", checks=checks))
    assert done["det"]["basis"] == "observed"
    assert done["llm"]["basis"] == "inferred"
    assert done["err"]["basis"] == "missing"
    assert done["skip"]["basis"] == "missing"


def test_basis_simulated_and_not_applicable() -> None:
    meta = CheckMeta(id="p", name="P", description="", category=Category.PAYMENTS,
                     kind=Kind.DETERMINISTIC)
    mock = CheckResult(id="p", status=Status.PASS, score=90, summary="", data={"source": "mock"})
    na = CheckResult(id="p", status=Status.SKIPPED, score=None, summary="",
                     data={"not_applicable": True})
    assert runner.basis_for(meta, mock) == "simulated"
    assert runner.basis_for(meta, na) is None


# -- cache: replay and fallback -----------------------------------------------


async def test_cache_replays_recent_scan(tmp_path) -> None:
    from app.core.cache import ScanCache

    cache = ScanCache(tmp_path, ttl_s=3600)
    settings = fast_settings(cache_replay_delay_s=0)
    first = await collect("shop.example.it", checks=[make_check("a", score=60)],
                          cache=cache, settings=settings)
    assert first[-1][1]["cached_at"] is None
    # Same URL again: the live check would now score 100, but the cache wins.
    second = await collect("shop.example.it", checks=[make_check("a", score=100)],
                           cache=cache, settings=settings)
    assert names(second) == ["scan.started", "check.started", "check.completed", "scan.completed"]
    summary = second[-1][1]
    assert summary["cached_at"] and summary["score"] == 60
    assert summary["warnings"][0].startswith("Results from the scan of")
    # fresh=True ignores the cache.
    third = await collect("shop.example.it", checks=[make_check("a", score=100)],
                          cache=cache, settings=settings, fresh=True)
    assert third[-1][1]["score"] == 100 and third[-1][1]["cached_at"] is None


async def test_cache_fallback_when_live_check_errors(tmp_path) -> None:
    from app.core.cache import ScanCache

    cache = ScanCache(tmp_path, ttl_s=0)  # never replay, fallback only
    await collect("shop.example.it", checks=[make_check("a", score=55), make_check("b")],
                  cache=cache)
    events = await collect(
        "shop.example.it",
        checks=[make_check("a", raises=RuntimeError("429 quota")), make_check("b", score=90)],
        cache=cache,
    )
    done = completed(events)
    assert done["a"]["status"] == "pass" and done["a"]["score"] == 55
    assert done["a"]["cached_at"] and done["a"]["details"][0].startswith("Live check failed")
    assert done["b"]["score"] == 90 and done["b"]["cached_at"] is None
    assert any("failed live" in w for w in events[-1][1]["warnings"])


async def test_cache_never_used_with_iban(tmp_path) -> None:
    from app.core.cache import ScanCache

    cache = ScanCache(tmp_path, ttl_s=3600)
    await collect("shop.example.it", "IT60X0542811101000000123456",
                  checks=[make_check("a")], cache=cache)
    assert list(tmp_path.iterdir()) == []
