"""Web search for agentic checks, backed by Tavily (https://docs.tavily.com)."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.services.retry import NO_RETRY, RetryPolicy, request_with_retry


class SearchUnavailable(RuntimeError):
    pass


@dataclass
class SearchHit:
    title: str
    url: str
    content: str  # snippet / extracted content
    score: float = 0.0


class SearchClient:
    def __init__(
        self, http: httpx.AsyncClient, api_key: str | None, *, retry: RetryPolicy | None = None
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._retry = retry or NO_RETRY

    @property
    def available(self) -> bool:
        return bool(self._api_key)

    async def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        depth: str = "basic",  # "basic" | "advanced" (advanced costs 2 credits)
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
        timeout: float = 20.0,
    ) -> list[SearchHit]:
        if not self.available:
            raise SearchUnavailable("TAVILY_API_KEY not set")
        payload: dict = {"query": query, "max_results": max_results, "search_depth": depth}
        if include_domains:
            payload["include_domains"] = include_domains
        if exclude_domains:
            payload["exclude_domains"] = exclude_domains
        try:
            r = await request_with_retry(
                lambda: self._http.post(
                    "https://api.tavily.com/search",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                    timeout=timeout,
                ),
                self._retry,
                "Tavily search",
            )
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise SearchUnavailable(f"Tavily search failed: {e}") from e
        return [
            SearchHit(
                title=h.get("title", ""),
                url=h.get("url", ""),
                content=h.get("content", ""),
                score=float(h.get("score") or 0.0),
            )
            for h in r.json().get("results", [])
        ]
