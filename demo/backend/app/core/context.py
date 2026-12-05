"""Per-scan context handed to every check."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.config import Settings
from app.core.models import CheckResult
from app.services.llm import LLMClient
from app.services.search import SearchClient

USER_AGENT = "Mozilla/5.0 (compatible; KYM-Scanner/0.1; +https://example.test/kym)"


@dataclass
class Page:
    url: str  # final URL after redirects
    status: int
    html: str
    headers: dict[str, str]

    @property
    def soup(self) -> BeautifulSoup:
        return BeautifulSoup(self.html, "lxml")

    @property
    def text(self) -> str:
        """Visible text, whitespace-collapsed."""
        soup = self.soup
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        return " ".join(soup.get_text(" ").split())


@dataclass
class ScanContext:
    url: str  # normalized absolute URL the user asked to scan
    domain: str  # host without leading "www."
    iban: str | None
    settings: Settings
    http: httpx.AsyncClient
    llm: LLMClient
    search: SearchClient
    results: dict[str, CheckResult] = field(default_factory=dict)
    _pages: dict[str, Page | None] = field(default_factory=dict, repr=False)
    _locks: dict[str, asyncio.Lock] = field(default_factory=dict, repr=False)

    def dep(self, check_id: str) -> CheckResult | None:
        """Result of a dependency declared in meta.depends_on (None if absent)."""
        return self.results.get(check_id)

    async def homepage(self) -> Page | None:
        return await self.fetch(self.url)

    async def fetch(self, url_or_path: str) -> Page | None:
        """GET a page of the scanned site (or any absolute URL), cached per scan.

        Returns None on network errors. Non-2xx responses are returned as Page.
        """
        url = urljoin(self.url, url_or_path)
        lock = self._locks.setdefault(url, asyncio.Lock())
        async with lock:
            if url in self._pages:
                return self._pages[url]
            try:
                r = await self.http.get(url, headers={"User-Agent": USER_AGENT})
                page: Page | None = Page(
                    url=str(r.url), status=r.status_code, html=r.text, headers=dict(r.headers)
                )
            except httpx.HTTPError:
                page = None
            self._pages[url] = page
            return page


def normalize_url(raw: str) -> tuple[str, str]:
    """Return (absolute https URL, domain without www). Raises ValueError."""
    raw = raw.strip()
    if not raw:
        raise ValueError("empty URL")
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    if any(c.isspace() for c in raw):
        raise ValueError(f"invalid URL: {raw}")
    if parsed.scheme not in ("http", "https") or not parsed.hostname or "." not in parsed.hostname:
        raise ValueError(f"invalid URL: {raw}")
    host = parsed.hostname.lower()
    labels = host.split(".")
    if any(not lbl or len(lbl) > 63 or not all(c.isalnum() or c == "-" for c in lbl)
           or lbl.startswith("-") or lbl.endswith("-") for lbl in labels):
        raise ValueError(f"invalid URL: {raw}")
    domain = host[4:] if host.startswith("www.") else host
    path = parsed.path or "/"
    url = f"{parsed.scheme}://{host}{':' + str(parsed.port) if parsed.port else ''}{path}"
    if parsed.query:
        url += f"?{parsed.query}"
    return url, domain
