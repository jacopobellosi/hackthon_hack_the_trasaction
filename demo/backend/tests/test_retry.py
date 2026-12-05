"""Retry/backoff for OpenRouter (LLMClient) and Tavily (SearchClient). respx, no real sleeps."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import respx

from app.config import Settings
from app.services import retry
from app.services.llm import LLMClient, LLMUnavailable
from app.services.retry import RetryPolicy, parse_retry_after
from app.services.search import SearchClient, SearchUnavailable

OR_URL = "https://openrouter.ai/api/v1/chat/completions"
TAVILY_URL = "https://api.tavily.com/search"
POLICY = RetryPolicy(attempts=3, backoff_s=1.0, max_wait_s=10.0)


def ok(content: str = '{"ok": true}') -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    waits: list[float] = []

    async def fake_sleep(s: float) -> None:
        waits.append(s)

    monkeypatch.setattr(retry, "sleep", fake_sleep)
    return waits


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as c:
        yield c


def llm(http: httpx.AsyncClient, models: list[str], policy: RetryPolicy = POLICY) -> LLMClient:
    return LLMClient(http, "test-key", models, retry=policy)


# -- policy ---------------------------------------------------------------------------


def test_delay_is_exponential_with_jitter_and_capped() -> None:
    for _ in range(50):
        assert 1.0 <= POLICY.delay(0) <= 1.5
        assert 2.0 <= POLICY.delay(1) <= 3.0
        assert 4.0 <= POLICY.delay(2) <= 6.0
        assert POLICY.delay(5) == 10.0
    assert POLICY.delay(0, retry_after=3) == 3
    assert POLICY.delay(0, retry_after=120) == 10.0  # Retry-After capped


def test_parse_retry_after() -> None:
    assert parse_retry_after(httpx.Response(429, headers={"Retry-After": "7"})) == 7.0
    assert parse_retry_after(httpx.Response(429)) is None
    assert parse_retry_after(httpx.Response(429, headers={"Retry-After": "garbage"})) is None
    past = parse_retry_after(
        httpx.Response(429, headers={"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}))
    assert past == 0.0


def test_policy_from_settings() -> None:
    s = Settings(_env_file=None, retry_attempts=0, retry_backoff_s=2, retry_max_wait_s=5)
    assert RetryPolicy.from_settings(s) == RetryPolicy(attempts=1, backoff_s=2, max_wait_s=5)
    d = Settings(_env_file=None)
    assert RetryPolicy.from_settings(d) == RetryPolicy(attempts=3, backoff_s=1.0, max_wait_s=10.0)
    assert d.llm_timeout_s == 90 and d.agentic_check_timeout_s is None


# -- LLM ------------------------------------------------------------------------------


@respx.mock
async def test_llm_retries_same_model_then_succeeds(http, sleeps) -> None:
    route = respx.post(OR_URL).mock(side_effect=[
        httpx.Response(429, headers={"Retry-After": "4"}),
        httpx.Response(503),
        ok("hello"),
    ])
    assert await llm(http, ["m1"]).complete([{"role": "user", "content": "hi"}]) == "hello"
    assert route.call_count == 3
    assert sleeps[0] == 4.0  # Retry-After honoured
    assert 2.0 <= sleeps[1] <= 3.0  # second backoff step


@respx.mock
async def test_llm_retries_network_errors_and_timeouts(http, sleeps) -> None:
    respx.post(OR_URL).mock(side_effect=[
        httpx.ConnectError("down"), httpx.ReadTimeout("slow"), ok("fine")])
    assert await llm(http, ["m1"]).complete([]) == "fine"
    assert len(sleeps) == 2


@respx.mock
async def test_llm_moves_to_next_model_after_attempts(http, sleeps) -> None:
    models_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        model = json.loads(request.content)["model"]
        models_called.append(model)
        return httpx.Response(429) if model == "m1" else ok("from m2")

    respx.post(OR_URL).mock(side_effect=handler)
    assert await llm(http, ["m1", "m2"]).complete([]) == "from m2"
    assert models_called == ["m1", "m1", "m1", "m2"]
    assert len(sleeps) == 2  # no wait after the last attempt of m1


@respx.mock
async def test_llm_non_retryable_error_skips_to_next_model(http, sleeps) -> None:
    route = respx.post(OR_URL).mock(side_effect=[httpx.Response(404), ok("m2")])
    assert await llm(http, ["gone", "m2"]).complete([]) == "m2"
    assert route.call_count == 2 and sleeps == []


@respx.mock
async def test_llm_all_models_fail(http, sleeps) -> None:
    respx.post(OR_URL).mock(return_value=httpx.Response(500))
    with pytest.raises(LLMUnavailable):
        await llm(http, ["m1", "m2"]).complete([])
    assert len(sleeps) == 4


@respx.mock
async def test_llm_json_mode_falls_back_without_response_format(http, sleeps) -> None:
    import json

    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        return httpx.Response(400) if "response_format" in body else ok('```json\n{"a": 1}\n```')

    respx.post(OR_URL).mock(side_effect=handler)
    assert await llm(http, ["m1"]).complete_json("sys", "user") == {"a": 1}
    assert bodies[0]["response_format"] == {"type": "json_object"}
    assert "response_format" not in bodies[1]


@respx.mock
async def test_llm_default_timeout_and_override(http, sleeps) -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.extensions["timeout"])
        return ok()

    respx.post(OR_URL).mock(side_effect=handler)
    client = LLMClient(http, "k", ["m"])
    await client.complete([])
    await client.complete([], timeout=5)
    assert seen[0]["read"] == 90.0 and seen[1]["read"] == 5


@respx.mock
async def test_llm_without_policy_does_not_retry(http, sleeps) -> None:
    route = respx.post(OR_URL).mock(return_value=httpx.Response(429))
    with pytest.raises(LLMUnavailable):
        await LLMClient(http, "k", ["m"]).complete([])
    assert route.call_count == 1 and sleeps == []


# -- search ---------------------------------------------------------------------------


@respx.mock
async def test_search_retries_then_returns_hits(http, sleeps) -> None:
    respx.post(TAVILY_URL).mock(side_effect=[
        httpx.Response(502),
        httpx.ReadTimeout("slow"),
        httpx.Response(200, json={"results": [{"title": "T", "url": "https://x.test",
                                               "content": "c", "score": 0.5}]}),
    ])
    hits = await SearchClient(http, "k", retry=POLICY).search("shop reviews")
    assert [h.url for h in hits] == ["https://x.test"]
    assert len(sleeps) == 2


@respx.mock
async def test_search_gives_up_after_attempts(http, sleeps) -> None:
    route = respx.post(TAVILY_URL).mock(return_value=httpx.Response(429))
    with pytest.raises(SearchUnavailable):
        await SearchClient(http, "k", retry=POLICY).search("q")
    assert route.call_count == 3


@respx.mock
async def test_search_network_failure_raises_unavailable(http, sleeps) -> None:
    respx.post(TAVILY_URL).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(SearchUnavailable):
        await SearchClient(http, "k", retry=POLICY).search("q")
    assert len(sleeps) == 2


@respx.mock
async def test_search_client_error_is_not_retried(http, sleeps) -> None:
    route = respx.post(TAVILY_URL).mock(return_value=httpx.Response(401))
    with pytest.raises(SearchUnavailable):
        await SearchClient(http, "k", retry=POLICY).search("q")
    assert route.call_count == 1 and sleeps == []


async def test_daily_quota_429_is_not_retried(respx_mock):
    import httpx as _httpx
    from app.services.retry import RetryPolicy, request_with_retry
    route = respx_mock.post("https://quota.test/x").respond(
        429, json={"error": {"message": "Rate limit exceeded: free-models-per-day."}})
    async with _httpx.AsyncClient() as h:
        r = await request_with_retry(lambda: h.post("https://quota.test/x"),
                                     RetryPolicy(attempts=3, backoff_s=0.01, max_wait_s=0.01), "t")
    assert r.status_code == 429 and route.call_count == 1


async def test_mandatory_reasoning_model_gets_low_effort(respx_mock):
    import json as _json

    import httpx as _httpx

    from app.services import llm as llm_mod

    llm_mod._MANDATORY_REASONING.discard("g/m")
    sent = []

    def handler(request):
        body = _json.loads(request.content)
        sent.append(body.get("reasoning"))
        if body.get("reasoning") == {"enabled": False}:
            return _httpx.Response(400, json={"error": {"message": "Reasoning is mandatory for this endpoint and cannot be disabled."}})
        return _httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}]})

    respx_mock.post("https://or.test/v1/chat/completions").mock(side_effect=handler)
    async with _httpx.AsyncClient() as h:
        c = llm_mod.LLMClient(h, "k", ["g/m"], "https://or.test/v1")
        assert await c.complete_json("s", "u") == {"ok": True}
        assert await c.complete_json("s", "u") == {"ok": True}
    assert sent == [{"enabled": False}, {"effort": "low"}, {"effort": "low"}]
