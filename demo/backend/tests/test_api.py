"""HTTP API + SSE stream. Fake checks, fake DNS, mocked HTTP: no live network."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
import respx

from app import main
from app.core import registry, runner
from app.core.models import Category, Kind
from app.main import app, settings
from tests.test_runner import UNRESOLVABLE, make_check


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    async def fake_resolve(host: str) -> bool:
        return host != UNRESOLVABLE

    monkeypatch.setattr(runner, "resolve_host", fake_resolve)
    checks = (
        make_check("piva_presence", score=90, category=Category.IDENTITY, weight=2),
        make_check("vies_lookup", score=30, cap=30, depends_on=("piva_presence",),
                   category=Category.IDENTITY),
        make_check("online_reputation", status="warn", score=60, kind=Kind.AGENTIC,
                   category=Category.REPUTATION, delay=0.05),
    )
    monkeypatch.setattr(registry, "load_checks", lambda: checks)
    with respx.mock(assert_all_called=False) as router:
        router.route(host="test").pass_through()  # the ASGI app itself
        router.get(url__regex=r"https://shop\.example\.it/.*").mock(
            return_value=httpx.Response(200, html="<html>shop</html>")
        )
        yield


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def parse_sse(body: str) -> list[tuple[str, Any]]:
    events = []
    for block in body.replace("\r\n", "\n").split("\n\n"):
        name, data = None, []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].lstrip())
        if name:
            events.append((name, json.loads("\n".join(data))))
    return events


async def test_health(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_checks_lists_registered_metas(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/checks")
    assert r.status_code == 200
    body = r.json()
    assert [m["id"] for m in body] == ["piva_presence", "vies_lookup", "online_reputation"]
    assert body[1] == {
        "id": "vies_lookup", "name": "Vies_Lookup", "description": "Fake vies_lookup",
        "category": "identity", "kind": "deterministic", "weight": 1.0,
        "depends_on": ["piva_presence"],
    }


VALID_IBAN = "IT60X0542811101000000123456"


async def start_scan(client: httpx.AsyncClient, url: str, iban: str | None = None) -> str:
    body: dict[str, Any] = {"url": url}
    if iban is not None:
        body["iban"] = iban
    r = await client.post("/api/scans", json=body)
    assert r.status_code == 201, r.text
    return r.json()["scan_id"]


async def stream(client: httpx.AsyncClient, scan_id: str) -> list[tuple[str, Any]]:
    r = await client.get(f"/api/scans/{scan_id}/events")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    return parse_sse(r.text)


async def test_scan_streams_sse_events(client: httpx.AsyncClient) -> None:
    scan_id = await start_scan(client, "shop.example.it", VALID_IBAN)
    events = await stream(client, scan_id)
    names = [n for n, _ in events]
    assert names[0] == "scan.started" and names[-1] == "scan.completed"
    assert names.count("check.started") == names.count("check.completed") == 3

    started = events[0][1]
    assert started["scan_id"] == scan_id
    assert started["domain"] == "shop.example.it" and started["iban_provided"] is True
    assert len(started["checks"]) == 3

    # vies_lookup starts only after piva_presence completed
    i_piva = next(i for i, (n, p) in enumerate(events)
                  if n == "check.completed" and p["id"] == "piva_presence")
    assert events.index(("check.started", {"id": "vies_lookup"})) > i_piva

    summary = events[-1][1]
    assert summary["scan_id"] == scan_id
    # round((90*2 + 30 + 60) / 4) = 68 (half-up of 67.5) -> capped at 30
    assert summary["score"] == 30 and summary["grade"] == "risky"
    assert summary["caps_applied"] == [
        {"check_id": "vies_lookup", "cap": 30, "reason": "vies_lookup summary"}]
    assert summary["category_scores"]["identity"] == 51  # risk-weighted: the 30 counts ~3x
    assert summary["category_scores"]["reputation"] == 60
    assert summary["category_scores"]["domain"] is None
    assert summary["coverage"] == 1.0
    assert summary["warnings"] == []


async def test_iban_is_normalised_and_never_logged(client: httpx.AsyncClient,
                                                   caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("DEBUG")
    scan_id = await start_scan(client, "shop.example.it", "it60 x054 2811 1010 0000 0123 456")
    pending = main.store._scans[scan_id]
    assert pending.iban == VALID_IBAN
    events = await stream(client, scan_id)
    assert events[0][1]["iban_provided"] is True
    assert VALID_IBAN not in caplog.text and "0000 0123" not in caplog.text
    assert "IT60…3456" in caplog.text


async def test_blank_iban_is_ignored(client: httpx.AsyncClient) -> None:
    events = await stream(client, await start_scan(client, "shop.example.it", "   "))
    assert events[0][1]["iban_provided"] is False


async def test_stream_is_one_shot(client: httpx.AsyncClient) -> None:
    scan_id = await start_scan(client, "shop.example.it")
    await stream(client, scan_id)
    r = await client.get(f"/api/scans/{scan_id}/events")
    assert r.status_code == 404
    assert r.json() == {"detail": "Scan not found, expired or already started."}


async def test_unknown_scan_is_404(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/scans/nope/events")).status_code == 404


async def test_scan_expires_if_never_opened(client: httpx.AsyncClient,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(main, "store", main.ScanStore(clock=lambda: now[0]))
    fresh = await start_scan(client, "shop.example.it")
    stale = await start_scan(client, "shop.example.it")
    now[0] += 299
    await stream(client, fresh)  # still valid just before 5 minutes
    now[0] += 2
    assert (await client.get(f"/api/scans/{stale}/events")).status_code == 404
    assert len(main.store) == 0  # purged


async def test_scan_without_checks(client: httpx.AsyncClient,
                                   monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(registry, "load_checks", lambda: ())
    events = await stream(client, await start_scan(client, "example.com"))
    assert [n for n, _ in events] == ["scan.started", "scan.completed"]
    summary = events[1][1]
    assert summary["score"] is None and summary["grade"] == "unknown"
    assert summary["coverage"] == 0.0


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({"url": ""}, "valid website URL"),
        ({"url": "not a url"}, "valid website URL"),
        ({"url": "ftp://shop.example.it"}, "valid website URL"),
        ({"url": "shop.example.it", "iban": "IT61X0542811101000000123456"}, "IBAN is not valid"),
        ({"url": "shop.example.it", "iban": "hello"}, "IBAN is not valid"),
        ({}, "Invalid request"),
        ({"url": 42}, "Invalid request"),
    ],
)
async def test_create_scan_rejects_bad_input(client: httpx.AsyncClient, body: dict,
                                             detail: str) -> None:
    r = await client.post("/api/scans", json=body)
    assert r.status_code == 400
    assert detail in r.json()["detail"]
    assert "IT61X" not in r.text  # submitted IBAN never echoed back


async def test_create_scan_rejects_non_json(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/scans", content=b"url=x", headers={"content-type": "text/plain"})
    assert r.status_code == 400


async def test_unresolvable_domain_is_an_sse_error(client: httpx.AsyncClient) -> None:
    events = await stream(client, await start_scan(client, UNRESOLVABLE))
    assert [n for n, _ in events] == ["scan.error"]
    assert "does not resolve" in events[0][1]["message"]


async def test_old_get_scan_endpoint_is_gone(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/scan?url=shop.example.it&iban=" + VALID_IBAN)
    assert r.status_code in (404, 405)


async def test_disconnect_cancels_running_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate the SSE consumer going away mid-scan: the checks must be cancelled."""
    slow = make_check("slow", delay=30)
    monkeypatch.setattr(registry, "load_checks", lambda: (slow, make_check("fast")))
    scan_id = main.store.create("https://shop.example.it/", None)
    response = await main.scan_events(scan_id)
    gen = response.body_iterator
    seen = []
    async for ev in gen:
        seen.append(ev["event"])
        if ev["event"] == "check.completed":
            break
    await gen.aclose()
    assert type(slow).cancelled is True
    assert "scan.completed" not in seen


async def test_cors_allows_frontend_origin(client: httpx.AsyncClient) -> None:
    origin = settings.cors_origins.split(",")[0].strip()
    r = await client.get("/api/health", headers={"Origin": origin})
    assert r.headers["access-control-allow-origin"] == origin
    r = await client.get("/api/health", headers={"Origin": "http://evil.test"})
    assert "access-control-allow-origin" not in r.headers
    # preflight for the POST
    r = await client.options("/api/scans", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 200
    assert "POST" in r.headers["access-control-allow-methods"]


async def test_demo_shop_pages(client: httpx.AsyncClient) -> None:
    r = await client.get("/demo-shops/hidden-injection")
    assert r.status_code == 200 and "Elettro Sconti" in r.text
    assert (await client.get("/demo-shops/nope")).status_code == 404
    assert (await client.get("/demo-shops/..%2Fmain")).status_code == 404
