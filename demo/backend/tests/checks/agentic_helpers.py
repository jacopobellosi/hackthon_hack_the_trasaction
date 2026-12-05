"""Test helpers for agentic checks: mocked OpenRouter + Tavily (no live network)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from typing import Any

import httpx
import respx

from app.config import Settings
from app.core.models import CheckResult, Status

LLM_URL = "https://openrouter.ai/api/v1/chat/completions"
TAVILY_URL = "https://api.tavily.com/search"


def keyed_settings(*, llm: bool = True, search: bool = True) -> Settings:
    return Settings(
        _env_file=None,
        openrouter_api_key="sk-or-test-dummy" if llm else None,
        tavily_api_key="tvly-test-dummy" if search else None,
        openrouter_models="test/model-a:free",
    )


def llm_response(content: dict[str, Any] | str) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def hit(title: str, url: str, content: str) -> dict[str, Any]:
    return {"title": title, "url": url, "content": content, "score": 0.5}


def mock_llm(router: respx.MockRouter, *replies: dict[str, Any] | str) -> respx.Route:
    """Each LLM call consumes the next reply (the last one repeats)."""
    replies_l = list(replies)
    served = [0]

    def _side(request: httpx.Request) -> httpx.Response:
        n = served[0]
        served[0] += 1
        return llm_response(replies_l[min(n, len(replies_l) - 1)])

    route = router.post(LLM_URL).mock(side_effect=_side)
    return route


def mock_tavily(
    router: respx.MockRouter,
    results: list[dict[str, Any]] | Callable[[dict[str, Any]], list[dict[str, Any]]],
) -> respx.Route:
    def _side(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        res = results(payload) if callable(results) else results
        return httpx.Response(200, json={"results": res})

    return router.post(TAVILY_URL).mock(side_effect=_side)


def llm_prompts(route: respx.Route) -> list[tuple[str, str]]:
    """(system, user) of every LLM call made."""
    out = []
    for call in route.calls:
        msgs = json.loads(call.request.content)["messages"]
        out.append((msgs[0]["content"], msgs[1]["content"]))
    return out


def tavily_payloads(route: respx.Route) -> list[dict[str, Any]]:
    return [json.loads(c.request.content) for c in route.calls]


def dep(check_id: str, data: dict[str, Any], status: Status = Status.PASS) -> CheckResult:
    return CheckResult(id=check_id, status=status, score=90, summary="dep", data=data)


def evidence_urls(result: CheckResult) -> set[str]:
    return {e.url for e in result.evidence if e.url}


def assert_never_capped(results: Iterable[CheckResult]) -> None:
    for r in results:
        assert r.cap is None, f"agentic check {r.id} must never set cap"
