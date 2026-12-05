"""Shared helpers for the deterministic checks (site crawling, domain parsing).

The leading underscore keeps this module out of the check registry.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlparse

import tldextract

if TYPE_CHECKING:
    from app.core.context import Page, ScanContext

# Offline extractor: use the public suffix list snapshot bundled with tldextract
# (no network fetch at runtime, deterministic in tests).
_tld = tldextract.TLDExtract(suffix_list_urls=())


def split_domain(host: str) -> tuple[str, str, str]:
    """Return (subdomain, label, suffix), e.g. shop.amazon.co.uk -> (shop, amazon, co.uk)."""
    ext = _tld(host)
    return ext.subdomain, ext.domain, ext.suffix


def registrable_domain(host: str) -> str:
    _, label, suffix = split_domain(host)
    return f"{label}.{suffix}" if suffix else label


def page_ok(page: Page | None) -> bool:
    return page is not None and 200 <= page.status < 400 and bool(page.html)


def page_lang(page: Page) -> str | None:
    soup = page.soup
    html = soup.find("html")
    if html and html.get("lang"):
        return str(html.get("lang")).strip().lower()
    og = soup.find("meta", attrs={"property": "og:locale"})
    if og and og.get("content"):
        return str(og.get("content")).strip().lower()
    return None


def looks_italian(domain: str, page: Page | None) -> bool:
    """Italian merchant heuristic: .it TLD or Italian page language."""
    if domain.endswith(".it"):
        return True
    if page is not None and page_ok(page):
        lang = page_lang(page) or ""
        if lang.startswith("it"):
            return True
    return False


def bare_host(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def same_site(url: str, *domains: str) -> bool:
    """True if `url` is on one of `domains` (or a subdomain of one)."""
    host = (urlparse(url).hostname or "").lower()
    return any(d and (host == d or host.endswith("." + d)) for d in domains)


def find_links(page: Page, keywords: list[str], domain: str, limit: int = 6) -> list[str]:
    """Same-site links whose href or anchor text contains one of `keywords`.

    "Same site" = the scanned `domain` or the host `page` was served from after
    redirects (and their subdomains).

    Ordered by keyword priority (earlier keyword = more relevant), deduplicated.
    """
    # the scanned domain plus the host the page was actually served from
    # (e.g. shop.it redirecting to shop.com): links to either are on-site
    site_domains = {domain.lower(), bare_host(page.url)}
    scored: dict[str, int] = {}
    for a in page.soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        absolute = urljoin(page.url, href).split("#")[0]
        if not absolute.startswith("http") or not same_site(absolute, *site_domains):
            continue
        if absolute.rstrip("/") == page.url.rstrip("/"):
            continue
        haystack = (fold(href) + " " + fold(a.get_text(" "))).lower()
        for prio, kw in enumerate(keywords):
            if kw in haystack:
                scored[absolute] = min(scored.get(absolute, 999), prio)
                break
    return [u for u, _ in sorted(scored.items(), key=lambda kv: kv[1])][:limit]


async def fetch_many(ctx: ScanContext, urls: list[str]) -> list[Page]:
    pages = await asyncio.gather(*(ctx.fetch(u) for u in urls), return_exceptions=True)
    return [p for p in pages if not isinstance(p, BaseException) and page_ok(p)]


def body_text(page: Page) -> str:
    """Visible <body> text, whitespace-collapsed (unlike Page.text, without <title>)."""
    soup = page.soup
    root = soup.body or soup
    for tag in root(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()
    return " ".join(root.get_text(" ").split())


def fold(text: str) -> str:
    """Lowercase and strip accents ("Società" -> "societa")."""
    norm = unicodedata.normalize("NFKD", text)
    return "".join(c for c in norm if not unicodedata.combining(c)).lower()


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
