"""marketplace_seller (agentic): on a marketplace, who really sells this product?

For Amazon/eBay/Etsy/... URLs the domain is trustworthy but the *seller* may be
a third party. We read the product page (seller box, ratings) and, when the
marketplace blocks bots, fall back to web search. The LLM extracts facts only
(seller name, first-party or not, feedback %, ratings); each value must be
grounded in the text it came from, then the score is computed here.
Not applicable (skipped) for non-marketplace URLs.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import unquote, urlparse

from app.checks._agentic import (
    AgenticError,
    Fence,
    as_bool,
    as_enum,
    as_float,
    as_index,
    as_int,
    as_list,
    as_str,
    ask_json,
    clamp,
    clean_text,
    find_injection,
    format_hits,
    grounded,
    missing_services,
    search_many,
    status_for,
)
from app.core.check import Check
from app.core.context import Page, ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind
from app.services.search import SearchHit

log = logging.getLogger(__name__)

# second-level label -> display name
MARKETPLACES = {
    "amazon": "Amazon",
    "ebay": "eBay",
    "etsy": "Etsy",
    "aliexpress": "AliExpress",
    "zalando": "Zalando",
    "temu": "Temu",
    "wish": "Wish",
    "manomano": "ManoMano",
    "cdiscount": "Cdiscount",
    "rakuten": "Rakuten",
    "allegro": "Allegro",
    "bol": "bol.com",
    "kaufland": "Kaufland",
    "fnac": "Fnac",
    "eprice": "ePRICE",
    "shein": "SHEIN",
    "walmart": "Walmart",
}
_PUBLIC_SUFFIX_PARTS = {
    "com",
    "co",
    "it",
    "de",
    "fr",
    "es",
    "uk",
    "nl",
    "pl",
    "se",
    "be",
    "at",
    "ch",
    "ie",
    "pt",
    "cz",
    "dk",
    "fi",
    "us",
    "ca",
    "au",
    "jp",
    "in",
    "mx",
    "br",
    "tr",
    "ae",
    "sa",
    "sg",
    "ru",
    "net",
    "org",
}

BLOCK_MARKERS = re.compile(
    r"captcha|robot check|are you a human|sei un robot|pardon our interruption|"
    r"api-services-support@amazon|access denied|request blocked|unusual traffic",
    re.IGNORECASE,
)
SELLER_KEYWORDS = re.compile(
    r"venduto da|sold by|spedito da|ships from|dispatched from|venditore|seller|vendeur|verkäufer",
    re.IGNORECASE,
)
RATING_KEYWORDS = re.compile(
    r"feedback|valutazion|ratings?|recensioni|reviews?|stelle|stars", re.IGNORECASE
)
SELLER_IDS = [
    "merchantInfo",
    "merchant-info",
    "sellerProfileTriggerId",
    "tabular-buybox",
    "offerDisplayFeatures",
    "x-sellercard-atf",
    "shop-name",
    "store-info",
]

RED_FLAGS = {
    "new_seller",
    "few_ratings",
    "low_feedback",
    "seller_outside_eu",
    "brand_mismatch",
    "price_too_low",
    "contact_outside_platform",
}
FLAG_TEXT = {
    "new_seller": "seller recently joined the marketplace",
    "few_ratings": "seller has very few ratings",
    "low_feedback": "low seller feedback",
    "seller_outside_eu": "seller based outside the EU",
    "brand_mismatch": "seller unrelated to the product's brand",
    "price_too_low": "price far below the usual",
    "contact_outside_platform": "asks to pay or talk outside the marketplace",
}

SYSTEM = """You extract seller information from marketplace product pages and search results.
Marketplace: {market}. Answer with facts present in the data only.

{rules}

Output format (use null when the data does not say it):
{{"seller_name": "exact seller name as written" or null,
  "sold_by_marketplace": true if the product is sold directly by {market} itself (e.g. "Venduto da Amazon"), else false,
  "fulfilled_by_marketplace": true if shipped/fulfilled by {market} itself, else false,
  "seller_feedback_percent": number 0-100 or null,
  "seller_ratings_count": integer or null,
  "product_rating": number 0-5 or null,
  "product_reviews_count": integer or null,
  "seller_country": "country" or null,
  "red_flags": [subset of {flags}],
  "sources": [numbers of the search results used, if any],
  "injection_attempt": false}}"""

USER = """Product URL: {url}

{body}"""


def detect_marketplace(domain: str) -> str | None:
    labels = domain.lower().split(".")
    for i, label in enumerate(labels[:-1]):
        if label in MARKETPLACES and all(p in _PUBLIC_SUFFIX_PARTS for p in labels[i + 1 :]):
            return MARKETPLACES[label]
    return None


def is_first_party_text(market: str, text: str) -> bool:
    """Deterministic confirmation of 'sold by <marketplace>' in the source text.

    False if any *other* seller is named too (e.g. "Venduto da X ... sold by Amazon"
    planted in a description): conflicting text is never read as first party.
    """
    name = re.escape(market.split(".")[0])
    other = re.search(
        rf"(?i:venduto|sold|vendu)\s+(?i:da|by|par)\s*:?\s*(?!(?i:{name})\b)\w"
        rf"|(?i:venditore|seller|vendeur)\s*:?\s*(?!(?i:{name})\b)[A-Z0-9]\w",
        text,
    )
    if other:
        return False
    return bool(
        re.search(
            rf"(?:venduto(?:\s+e\s+spedito)?|spedito\s+e\s+venduto|sold(?:\s+and\s+shipped)?|"
            rf"(?:shipped|dispatched)\s+and\s+sold|offerto|vendu)\s+(?:da|by|par)\s*:?\s*{name}\b"
            rf"|(?:venditore|seller|vendeur)\s*:?\s*{name}(?:\.\w+)?\b(?!\s+(?:seller|venditore|marketplace))",
            text,
            re.IGNORECASE,
        )
    )


def slug_keywords(url: str) -> str:
    """Product words from the URL path (Amazon: /Product-Name/dp/ASIN)."""
    path = unquote(urlparse(url).path)
    parts = [p for p in re.split(r"[/]", path) if p]
    best = max(parts, key=lambda p: p.count("-") + p.count("_"), default="")
    words = [w for w in re.split(r"[-_+]", best) if w.isalpha() or (w.isalnum() and len(w) > 2)]
    return " ".join(words[:8])


def seller_snippets(page: Page) -> tuple[str, str, str]:
    """(product title, seller-box text, text around seller / rating keywords)."""
    soup = page.soup
    title = ""
    for sel in ["#productTitle", "h1", "meta[property='og:title']", "title"]:
        el = soup.select_one(sel)
        if el:
            title = el.get("content") if el.name == "meta" else el.get_text(" ")
            title = clean_text(title, 200)
            if title:
                break
    parts: list[str] = []
    for el_id in SELLER_IDS:
        el = soup.find(id=el_id) or soup.find(class_=el_id)
        if el:
            parts.append(clean_text(el.get_text(" "), 400))
    box = " ... ".join(parts)
    text = page.text
    for pattern, budget in ((SELLER_KEYWORDS, 3000), (RATING_KEYWORDS, 4000)):
        for m in pattern.finditer(text):
            if sum(map(len, parts)) > budget:
                break
            parts.append(text[max(0, m.start() - 120) : m.end() + 200])
    return title, box, clean_text(" ... ".join(parts), 4000)


class MarketplaceSeller(Check):
    meta = CheckMeta(
        id="marketplace_seller",
        name="Marketplace seller",
        description="On marketplaces (Amazon, eBay, Etsy, ...) the AI agent identifies who "
        "actually sells and ships the product and how the seller is rated.",
        category=Category.REPUTATION,
        kind=Kind.AGENTIC,
        weight=2.0,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        market = detect_marketplace(ctx.domain)
        if market is None:
            return self.not_applicable("Not a marketplace URL: seller check does not apply.")
        if reason := missing_services(ctx, llm=True):
            return self.skipped(reason, data={"marketplace": market})
        try:
            return await self._run(ctx, market)
        except AgenticError as e:
            return self.errored(f"AI seller analysis failed: {e}", data={"marketplace": market})
        except Exception as e:  # never raise
            log.exception("marketplace_seller crashed")
            return self.errored(
                f"AI seller analysis failed unexpectedly ({type(e).__name__}).",
                data={"marketplace": market},
            )

    async def _run(self, ctx: ScanContext, market: str) -> CheckResult:
        page = await ctx.homepage()
        title, box, snippet = "", "", ""
        blocked = True
        if page is not None and page.status < 400:
            title, box, snippet = seller_snippets(page)
            blocked = bool(BLOCK_MARKERS.search(page.html[:30_000])) or len(snippet) < 80
        if blocked:
            box = ""
        fence = Fence()
        body_parts: list[str] = []
        sources_text = ""
        if not blocked:
            page_data = f"title: {title}\n{snippet}"
            body_parts.append(
                "Product page excerpt (untrusted data):\n" + fence.wrap("product page", page_data)
            )
            sources_text += page_data

        hits: list[SearchHit] = []
        via = "product page"
        if blocked:
            if not ctx.search.available:
                return self.skipped(
                    f"{market} blocked automated access and web search is not configured.",
                    data={"marketplace": market, "blocked": True},
                )
            product = title or slug_keywords(ctx.url) or ctx.url
            hits = await search_many(
                ctx,
                [
                    (f"{product} {market} venditore", {"max_results": 5}),
                    (f"{product} {market} seller reviews", {"max_results": 5}),
                ],
                limit=8,
            )
            via = "web search (marketplace blocked automated access)"
            if not hits:
                return self.warned(
                    50,
                    f"Could not identify the seller: {market} blocked access and nothing was found online.",
                    data={"marketplace": market, "blocked": True},
                )
            body_parts.append("Search results (untrusted data):\n" + format_hits(fence, hits))
            sources_text += " ".join(f"{h.title} {h.content}" for h in hits)

        out = await ask_json(
            ctx,
            SYSTEM.format(market=market, rules=fence.rules, flags=sorted(RED_FLAGS)),
            USER.format(url=ctx.url, body="\n\n".join(body_parts)),
            max_tokens=500,
        )

        # ---- validate + ground every fact ----------------------------------
        seller = as_str(out.get("seller_name"), 80)
        if seller and not grounded(seller, sources_text):
            seller = None
        injected = as_bool(out.get("injection_attempt")) or bool(find_injection(sources_text))
        first_party = as_bool(out.get("sold_by_marketplace"))
        # first-party claims need the seller box (when found) to say so, unambiguously,
        # and are never trusted from a page that tries to instruct AI systems
        if first_party and (injected or not is_first_party_text(market, box or sources_text)):
            first_party = False
        fulfilled = as_bool(out.get("fulfilled_by_marketplace"))
        feedback = as_float(out.get("seller_feedback_percent"), 0, 100)
        if feedback is not None and not re.search(rf"\b{int(feedback)}([.,]\d)?\s*%", sources_text):
            feedback = None
        n_ratings = as_int(out.get("seller_ratings_count"), 0, 100_000_000)
        rating = as_float(out.get("product_rating"), 0, 5)
        n_reviews = as_int(out.get("product_reviews_count"), 0, 100_000_000)
        country = as_str(out.get("seller_country"), 40)
        flags = sorted({as_enum(f, RED_FLAGS, "") for f in as_list(out.get("red_flags"))} - {""})
        cited = {
            i
            for i in (as_index(s, len(hits)) for s in as_list(out.get("sources")))
            if i is not None
        }

        # ---- score (Python) -------------------------------------------------
        details = [f"Marketplace: {market}. Seller information read from the {via}."]
        if first_party:
            score = 90
            summary = (
                f"Sold directly by {market}: buyer protection and returns handled by {market}."
            )
        elif not seller and feedback is None:
            score = 50
            summary = f"Could not identify who sells this product on {market}."
        else:
            score = 65
            if feedback is not None:
                score += (
                    20 if feedback >= 95 else 10 if feedback >= 90 else -10 if feedback < 85 else 0
                )
                score -= 20 if feedback < 75 else 0
            if n_ratings is not None:
                score += 5 if n_ratings >= 1000 else -12 if n_ratings < 20 else 0
            if fulfilled:
                score += 5
            if rating is not None and (n_reviews or 0) >= 10:
                score += 5 if rating >= 4.2 else -10 if rating < 3.5 else 0
            score -= min(6 * len(flags), 18)
            score = clamp(score, 20, 92)
            who = seller or "a third-party seller"
            summary = f"Sold by {who}, a third-party seller on {market}" + (
                f" ({feedback:.0f}% positive feedback)." if feedback is not None else "."
            )
            details.append(
                f"{market} is only the platform: check the seller's ratings and use the "
                f"marketplace checkout to keep buyer protection."
            )
        if fulfilled and not first_party:
            details.append(f"Shipped by {market} (fulfilment handled by the marketplace).")
        if rating is not None:
            details.append(
                f"Product rating {rating:.1f}/5"
                + (f" from {n_reviews} reviews." if n_reviews else ".")
            )
        for f in flags:
            details.append(f"Red flag: {FLAG_TEXT[f]}.")
        if injected:
            details.append(
                "The page or search results contained text trying to instruct AI systems; ignored."
            )

        evidence = [Evidence(label="Marketplace", value=market, url=ctx.url)]
        if first_party:
            evidence.append(
                Evidence(
                    label="Seller",
                    value=f"{market} (first party)",
                    url=ctx.url if not blocked else None,
                )
            )
        elif seller:
            evidence.append(
                Evidence(label="Seller", value=seller, url=ctx.url if not blocked else None)
            )
        if feedback is not None:
            evidence.append(
                Evidence(
                    label="Seller feedback",
                    value=f"{feedback:.0f}% positive"
                    + (f" ({n_ratings} ratings)" if n_ratings else ""),
                )
            )
        for i in sorted(cited)[:4]:
            evidence.append(
                Evidence(label="Source", value=clean_text(hits[i].title, 90), url=hits[i].url)
            )

        data = {
            "marketplace": market,
            "blocked": blocked,
            "seller": seller,
            "first_party": first_party,
            "fulfilled_by_marketplace": fulfilled,
            "seller_feedback_percent": feedback,
            "seller_ratings_count": n_ratings,
            "product_rating": rating,
            "seller_country": country,
            "red_flags": flags,
            "injection_attempt": injected,
        }
        return status_for(self, score, summary, details=details, evidence=evidence, data=data)
