"""Shared test helpers. Use respx to mock HTTP in check tests (no live network in tests)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from app.config import Settings
from app.core.context import ScanContext, normalize_url
from app.services.llm import LLMClient
from app.services.search import SearchClient


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(follow_redirects=True, timeout=5) as client:
        yield client


@pytest.fixture
def make_ctx(http: httpx.AsyncClient):
    """make_ctx("shop.example.it", iban=None, settings=Settings(...)) -> ScanContext"""

    def _make(url: str, *, iban: str | None = None, settings: Settings | None = None) -> ScanContext:
        s = settings or Settings(_env_file=None)
        norm, domain = normalize_url(url)
        return ScanContext(
            url=norm,
            domain=domain,
            iban=iban,
            settings=s,
            http=http,
            llm=LLMClient(http, s.openrouter_api_key, s.model_list, s.openrouter_base_url),
            search=SearchClient(http, s.tavily_api_key),
        )

    return _make
