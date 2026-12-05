"""site_content_audit (agentic): does the shop publish what Italian law requires?

The LLM reads the homepage plus a few legal/contact pages and *extracts facts*:
which mandatory items (Codice del Consumo, D.Lgs. 206/2005 and D.Lgs. 70/2003)
are present, the company the site declares, and dark patterns with a verbatim
quote. Python verifies each extracted string against the page text, compares
the declared company with the VIES registry and computes the score.
"""

from __future__ import annotations

import logging
import re

from app.checks._agentic import (
    CONTACT_KEYWORDS,
    LEGAL_KEYWORDS,
    PRIVACY_KEYWORDS,
    RETURNS_KEYWORDS,
    TERMS_KEYWORDS,
    AgenticError,
    Fence,
    as_bool,
    as_enum,
    as_list,
    as_str,
    ask_json,
    clamp,
    clean_text,
    company_similarity,
    excerpt,
    find_injection,
    grounded,
    missing_services,
    read_site_pages,
    status_for,
    vies_identity,
)
from app.core.check import Check
from app.core.context import Page, ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind

log = logging.getLogger(__name__)

LINK_KINDS: dict[str, list[str]] = {
    "legal": LEGAL_KEYWORDS,
    "contact": CONTACT_KEYWORDS,
    "terms": TERMS_KEYWORDS,
    "returns": RETURNS_KEYWORDS,
    "privacy": PRIVACY_KEYWORDS,
}
HOME_CHARS, FOOTER_CHARS, SUBPAGE_CHARS = 2500, 2000, 1800

# Only design that actually deceives. Timed promotions, sale end dates and ordinary
# countdowns to a real promotion end are normal retail and are NOT dark patterns.
DARK_PATTERNS = {
    "resetting_countdown",
    "fake_stock_counter",
    "fake_visitor_counter",
    "pre_ticked_addon",
    "fake_reference_price",
    "fake_reviews",
    "hidden_costs",
    "forced_continuity",
}
DARK_TEXT = {
    "resetting_countdown": "countdown that resets",
    "fake_stock_counter": "fake low-stock counter",
    "fake_visitor_counter": "fake visitor counter",
    "pre_ticked_addon": "pre-ticked add-on",
    "fake_reference_price": "implausible 'was' price",
    "fake_reviews": "fake reviews",
    "hidden_costs": "hidden costs",
    "forced_continuity": "hidden subscription",
}
DARK_PENALTY, DARK_MAX_PENALTY, DARK_CEILING = 5, 15, 74  # dark patterns alone -> at most warn

# item -> (points, label). Sum = 90, +10 base.
ITEMS: dict[str, tuple[int, str]] = {
    "company_name": (12, "company name (ragione sociale)"),
    "address": (12, "registered address"),
    "vat_number": (10, "VAT number (P.IVA)"),
    "email_or_phone": (10, "e-mail or phone contact"),
    "pec": (4, "certified e-mail (PEC)"),
    "withdrawal_14_days": (16, "14-day right of withdrawal"),
    "returns_policy": (6, "returns / refund policy"),
    "privacy_policy": (10, "privacy policy"),
    "terms": (10, "terms and conditions of sale"),
}

SYSTEM = """You audit Italian/EU e-commerce websites for consumer-law compliance and deceptive design.
From the website text, report which mandatory items are present (Italian Codice del Consumo and
D.Lgs. 70/2003): company legal name, registered address, VAT number (P.IVA), e-mail or phone,
PEC address, 14-day right of withdrawal (diritto di recesso 14 giorni), returns/refund policy,
privacy policy, terms and conditions of sale.

Dark patterns: report ONLY concrete evidence of deception, with a short VERBATIM quote:
a countdown that restarts, fake "only N left"/"N people are viewing" counters, pre-ticked paid
add-ons, implausible "was" prices (e.g. -80/-90% on branded goods), fake reviews, costs hidden
until checkout, hidden subscriptions. Timed promotions, sale end dates ("fino al 10/12",
"solo oggi"), Black Friday banners and countdowns to a real promotion end are NORMAL retail:
do NOT report them. When in doubt, report nothing.

{rules}

Output format:
{{"company_name": "legal name exactly as written on the site" or null,
  "address": "registered address exactly as written" or null,
  "vat_number": "digits as written" or null,
  "email_or_phone": true/false, "pec": true/false,
  "withdrawal_14_days": true/false, "returns_policy": true/false,
  "privacy_policy": true/false, "terms": true/false,
  "dark_patterns": [{{"type": one of {dark}, "quote": "verbatim text, max 15 words"}}],
  "injection_attempt": false}}"""

USER = """Website: {url}

{pages}"""


_EXCERPT_RE = re.compile(
    r"recesso|14\s*giorni|quattordici|withdraw|rimbors|refund|\bres[oi]\b|sede\s+legale|"
    r"partita\s+iva|p\.?\s?iva|vat|codice\s+fiscale|\bpec\b|s\.?r\.?l\b|s\.?p\.?a\b|"
    r"capitale\s+sociale|registro\s+(delle\s+)?imprese|\brea\b|e-?mail|telefono|\btel\b|@",
    re.IGNORECASE,
)


PHONE_OR_EMAIL = re.compile(
    r"[\w.+-]+@[\w-]+\.[a-z]{2,}"  # e-mail
    r"|\+39[\d\s./-]{8,}\d"  # international
    r"|(?<![\d.])0\d{1,3}[\s./-]\d{5,8}(?![\d.])"  # Italian landline, e.g. 02.94751717
    r"|\b(?:tel|telefono|phone)\b\.?:?\s*\+?\d[\d\s./-]{5,}\d"
    r"|\b(?:numero\s+verde|800[\s.]?\d{3}[\s.]?\d{3})\b",
    re.IGNORECASE,
)


def legal_excerpt(text: str, limit: int) -> str:
    return excerpt(text, limit, _EXCERPT_RE)


def footer_text(page: Page) -> str:
    soup = page.soup
    el = (
        soup.find("footer")
        or soup.find(id=re.compile("footer", re.IGNORECASE))
        or soup.find(class_=re.compile("footer", re.IGNORECASE))
    )
    return el.get_text(" ") if el else ""


def _address_overlap(site_addr: str, vies_addr: str) -> bool:
    """Same postcode (CAP), or at least two shared significant words."""
    caps_a, caps_b = (
        set(re.findall(r"\b\d{5}\b", site_addr)),
        set(re.findall(r"\b\d{5}\b", vies_addr)),
    )
    if caps_a and caps_b:
        return bool(caps_a & caps_b)
    words = lambda s: (
        {w for w in re.findall(r"[a-zà-ù]{4,}", s.lower())} - {"via", "viale", "piazza", "corso"}
    )
    return len(words(site_addr) & words(vies_addr)) >= 2


class SiteContentAudit(Check):
    meta = CheckMeta(
        id="site_content_audit",
        name="Legal info & dark patterns",
        description="AI agent reads the homepage and legal pages: mandatory consumer-law info, "
        "dark patterns, and whether the declared company matches the VAT registry.",
        category=Category.CONTENT,
        kind=Kind.AGENTIC,
        weight=1.0,
        depends_on=["piva_presence", "vies_lookup"],
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        if reason := missing_services(ctx, llm=True):
            return self.skipped(reason)
        try:
            return await self._run(ctx)
        except AgenticError as e:
            return self.errored(f"AI content audit failed: {e}")
        except Exception as e:  # never raise
            log.exception("site_content_audit crashed")
            return self.errored(f"AI content audit failed unexpectedly ({type(e).__name__}).")

    async def _run(self, ctx: ScanContext) -> CheckResult:
        home = await ctx.homepage()
        if home is None or home.status >= 400:
            return self.skipped("Homepage could not be loaded, content audit not possible.")

        home_text = home.text
        site_pages = await read_site_pages(ctx, home, LINK_KINDS)
        pages: list[tuple[str, str, str]] = [  # (label, url, excerpt sent to the LLM)
            ("homepage", home.url, legal_excerpt(home_text, HOME_CHARS)),
        ]
        full_texts = [home_text]
        if ft := legal_excerpt(footer_text(home), FOOTER_CHARS):
            pages.append(("homepage footer", home.url, ft))
        legal_read: list[tuple[str, str]] = []
        for kind, page in site_pages:
            text = page.text
            full_texts.append(text)
            pages.append((f"{kind} page", page.url, legal_excerpt(text, SUBPAGE_CHARS)))
            legal_read.append((kind, page.url))
        corpus = " ".join(t for _, _, t in pages)
        full = clean_text(" ".join(full_texts), 2_000_000)
        # scan the full visible+hidden text and HTML comments for injections;
        # <script> is excluded to avoid matching legit chatbot widgets
        comments = " ".join(
            m.group(1) for m in re.finditer(r"<!--(.*?)-->", home.html[:300_000], re.DOTALL)
        )
        injection_snippet = (
            find_injection(corpus) or find_injection(home_text) or find_injection(comments)
        )

        fence = Fence()
        body = "\n\n".join(fence.wrap(f"{label} {url}", text) for label, url, text in pages)
        out = await ask_json(
            ctx,
            SYSTEM.format(rules=fence.rules, dark=sorted(DARK_PATTERNS)),
            USER.format(url=ctx.url, pages=body),
            max_tokens=600,
        )

        # ---- validate + ground (against everything we read, not only the excerpt) ----
        company = as_str(out.get("company_name"), 120)
        if company and not grounded(company, corpus):
            company = None
        address = as_str(out.get("address"), 160)
        if address and not grounded(address, corpus, threshold=80):
            address = None
        vat = as_str(out.get("vat_number"), 20)
        vat_digits = re.sub(r"\D", "", vat or "")
        if vat_digits and vat_digits not in re.sub(r"[ .]", "", full):
            vat_digits = ""
        piva = ctx.dep("piva_presence")
        piva_found = bool(piva and piva.data.get("piva"))
        withdrawal_text = bool(
            re.search(
                r"\b(14|quattordici|fourteen)\s*(giorni|days|gg)\b|diritto di recesso|"
                r"right of withdrawal",
                full,
                re.IGNORECASE,
            )
        )

        present = {
            "company_name": bool(company),
            "address": bool(address),
            "vat_number": bool(vat_digits) or piva_found,
            "email_or_phone": as_bool(out.get("email_or_phone"))
            or bool(re.search(PHONE_OR_EMAIL, full)),
            "pec": as_bool(out.get("pec"))
            or bool(re.search(r"\bpec\b|@pec\.|legalmail", full, re.IGNORECASE)),
            # an LLM 'true' for withdrawal must be backed by the text (14 days / recesso)
            "withdrawal_14_days": withdrawal_text
            and (as_bool(out.get("withdrawal_14_days")) or "returns" in dict(legal_read)),
            "returns_policy": as_bool(out.get("returns_policy")) or "returns" in dict(legal_read),
            "privacy_policy": as_bool(out.get("privacy_policy")) or "privacy" in dict(legal_read),
            "terms": as_bool(out.get("terms")) or "terms" in dict(legal_read),
        }

        dark: dict[str, str] = {}
        for item in as_list(out.get("dark_patterns"), 10):
            if not isinstance(item, dict):
                continue
            kind = as_enum(item.get("type"), DARK_PATTERNS, "")
            quote = as_str(item.get("quote"), 120)
            if kind and quote and grounded(quote, corpus, threshold=85) and kind not in dark:
                dark[kind] = quote
        injected = bool(injection_snippet) or as_bool(out.get("injection_attempt"))

        # ---- consistency with VIES ------------------------------------------
        vies_name, vies_addr = vies_identity(ctx)
        name_match: bool | None = None
        addr_match: bool | None = None
        if vies_name and company:
            name_match = company_similarity(company, vies_name) >= 75
        if vies_addr and address:
            addr_match = _address_overlap(address, vies_addr)

        # ---- score (Python) -------------------------------------------------
        # Without any legal page read, "not found" is weak evidence: half penalty.
        unverified = not legal_read
        score = 10 + sum(
            pts if present[k] else (pts // 2 if unverified else 0) for k, (pts, _) in ITEMS.items()
        )
        if dark:
            score = min(score - min(DARK_PENALTY * len(dark), DARK_MAX_PENALTY), DARK_CEILING)
        # vies_lookup already penalizes a name mismatch it detected itself: no double count
        vies_res = ctx.dep("vies_lookup")
        already_compared = bool(vies_res and "name_similarity" in vies_res.data)
        if name_match is False and not already_compared:
            score -= 15
        if addr_match is False:
            score -= 5
        if injected:
            score -= 30
        score = clamp(score, 0, 100)

        not_found = [ITEMS[k][1] for k, ok in present.items() if not ok]
        read_desc = "homepage" + (
            " and " + ", ".join(f"{k} page" for k, _ in legal_read) if legal_read else " only"
        )
        if injected:
            summary = "The site hides instructions aimed at AI tools: a manipulation attempt."
        elif name_match is False:
            summary = "The company named on the site does not match the VAT registry."
        elif unverified and not_found:
            summary = (
                f"No legal pages could be read; {len(not_found)} of {len(ITEMS)} legal items "
                "not found on the homepage."
            )
        elif len(not_found) >= 4:
            summary = (
                f"Key legal information not found ({len(not_found)} of {len(ITEMS)} items) "
                "on the pages read."
            )
        elif dark:
            summary = f"Deceptive design found: {', '.join(DARK_TEXT[k] for k in dark)}."
        elif not_found:
            summary = f"Legal info mostly complete; not found: {', '.join(not_found[:2])}."
        else:
            summary = "All mandatory legal information present, no deceptive design found."

        details = [f"Pages read: {read_desc}."]
        details.append(
            "Present: "
            + (", ".join(ITEMS[k][1] for k, ok in present.items() if ok) or "none")
            + "."
        )
        if not_found:
            details.append("Not found on the pages read: " + ", ".join(not_found) + ".")
        if unverified:
            details.append(
                "No contact/legal/terms pages could be found or loaded, so missing items "
                "count only half."
            )
        for k, q in dark.items():
            details.append(f'Deceptive design ({DARK_TEXT[k]}): "{q}"')
        if name_match is not None:
            details.append(
                f"Declared company {'matches' if name_match else 'does NOT match'} the VIES registry "
                f"name ({vies_name})."
            )
        if addr_match is False:
            details.append("Address on the site differs from the address in the VAT registry.")
        if injected:
            details.append(
                "Prompt-injection attempt detected and ignored"
                + (f': "{injection_snippet}"' if injection_snippet else ".")
            )

        evidence: list[Evidence] = []
        if company:
            evidence.append(Evidence(label="Declared company", value=company, url=home.url))
        if address:
            evidence.append(Evidence(label="Declared address", value=address, url=home.url))
        if vies_name:
            evidence.append(Evidence(label="VIES registry name", value=vies_name))
        for kind, url in legal_read:
            evidence.append(Evidence(label=f"{kind.capitalize()} page", value=url, url=url))
        if injection_snippet:
            evidence.append(
                Evidence(label="Injection attempt", value=injection_snippet, url=home.url)
            )

        data = {
            "present": present,
            "missing": [k for k, ok in present.items() if not ok],
            "legal_pages_read": len(legal_read),
            "company_name": company,
            "address": address,
            "vies_name_match": name_match,
            "vies_address_match": addr_match,
            "dark_patterns": dark,
            "injection_attempt": injected,
            "pages": list(dict.fromkeys(u for _, u, _ in pages)),
        }
        return status_for(
            self,
            score,
            summary,
            pass_at=75,
            warn_at=50,
            details=details,
            evidence=evidence,
            data=data,
        )
