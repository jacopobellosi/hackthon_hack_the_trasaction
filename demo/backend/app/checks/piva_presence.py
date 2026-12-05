"""piva_presence: the Italian VAT number (P.IVA) must be shown on the website."""

from __future__ import annotations

import json
import re

from stdnum.eu import vat as eu_vat
from stdnum.it import iva

from app.checks._sitecrawl import body_text, fetch_many, find_links, looks_italian, page_ok
from app.checks.typosquatting import Brand, find_lookalike, load_brands
from app.core.check import Check
from app.core.context import Page, ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind

LEGAL_PAGE_KEYWORDS = [
    "note-legali",
    "note legali",
    "legal",
    "impressum",
    "dati-societari",
    "dati societari",
    "chi-siamo",
    "chi siamo",
    "about",
    "azienda",
    "company",
    "contatti",
    "contact",
    "condizioni",
    "termini",
    "terms",
    "conditions",
    "privacy",
    "informativa",
]

# Words that introduce a VAT number. Matched on the visible text.
KEYWORD_RE = re.compile(
    r"(partita\s+i\.?v\.?a\.?|part\.\s*iva|p\.\s?\.?\s?iva|\bp\s?iva\b|\bvat\s*(?:id|no|n|number|reg(?:istration)?\s*(?:no|number)?|code)?\b"
    r"|\bvat\b|\bp\.\s?i\.\s?(?=[:\s]*(?:it)?\s?\d)|\bmwst|\bust-?id(?:nr)?|\btva\b|\bnif\b|\bcif\b)",
    re.IGNORECASE,
)
# 11 digits possibly split by single spaces/dots, optional IT prefix
IT_NUMBER_RE = re.compile(r"(?<![\dA-Z])(?:IT[\s\-]?)?((?:\d[\s.]?){10}\d)(?!\d)", re.IGNORECASE)
IT_PREFIXED_RE = re.compile(r"(?<![A-Z0-9])IT\s?(\d{11})(?!\d)")
EU_NUMBER_RE = re.compile(
    r"(?<![A-Z0-9])(AT|BE|BG|CY|CZ|DE|DK|EE|EL|ES|FI|FR|HR|HU|IE|LT|LU|LV|MT|NL|PL|PT|RO|SE|SI|SK)"
    r"[\s\-]?([0-9A-Z][0-9A-Z.\s]{6,14}[0-9A-Z])"
)
LEGAL_FORM = (
    r"(?:S\.?\s?r\.?\s?l\.?(?:\s?s\.?)?|S\.?\s?p\.?\s?A\.?|S\.?\s?n\.?\s?c\.?|S\.?\s?a\.?\s?s\.?"
    r"|S\.?\s?a\.?\s?p\.?\s?a\.?|Soc\.?\s?Coop\.?(?:\s?a\s?r\.?\s?l\.?)?|S\.?\s?c\.?\s?a\.?\s?r\.?\s?l\.?"
    r"|GmbH|Ltd\.?|Limited|S\.?A\.?S\.?|B\.?V\.?|SE|AG|S\.?L\.?|Inc\.?|LLC)"
)
COMPANY_RE = re.compile(
    r"((?:[A-Z0-9][\w&'’\-]*\.?\s+){0,5}[A-Z0-9][\w&'’\-]*)\s*,?\s+((?i:"
    + LEGAL_FORM
    + r"))(?![\w])"
)
WINDOW_AFTER = 60
WINDOW_BEFORE = 200


class Candidate:
    def __init__(self, country: str, number: str, valid: bool, pos: int):
        self.country, self.number, self.valid, self.pos = country, number, valid, pos

    @property
    def full(self) -> str:
        return f"{self.country}{self.number}"


def _it_candidate(raw: str, pos: int) -> Candidate:
    digits = re.sub(r"\D", "", raw)
    return Candidate("IT", digits, iva.is_valid(digits), pos)


def find_vat_numbers(text: str) -> list[Candidate]:
    """All VAT-number-looking strings in `text`, in page order."""
    found: list[Candidate] = []
    seen: set[str] = set()

    def add(c: Candidate) -> None:
        if c.full not in seen:
            seen.add(c.full)
            found.append(c)

    for kw in KEYWORD_RE.finditer(text):
        window = text[kw.end() : kw.end() + WINDOW_AFTER]
        m_eu = EU_NUMBER_RE.search(window)
        m_it = IT_NUMBER_RE.search(window)
        if m_eu and (not m_it or m_eu.start() < m_it.start()):
            number = re.sub(r"[\s.\-]", "", m_eu.group(2))
            add(
                Candidate(
                    m_eu.group(1),
                    number,
                    eu_vat.is_valid(m_eu.group(1) + number),
                    kw.end() + m_eu.start(),
                )
            )
        elif m_it:
            add(_it_candidate(m_it.group(1), kw.end() + m_it.start()))
    for m in IT_PREFIXED_RE.finditer(text):  # "IT01234567890" without a keyword
        add(_it_candidate(m.group(1), m.start()))
    return found


def company_name_near(text: str, pos: int) -> str | None:
    """Best-effort legal name ("Rossi Moda S.r.l.") written just before position `pos`."""
    window = text[max(0, pos - WINDOW_BEFORE) : pos]
    matches = list(COMPANY_RE.finditer(window))
    if not matches:
        return None
    m = matches[-1]
    name = f"{m.group(1).strip()} {m.group(2).strip()}"
    # drop leading copyright noise: "© 2025 Rossi Moda Srl"
    name = re.sub(
        r"^(?:©|\(c\)|copyright)?\s*(?:\d{4}\s*[-–]?\s*)*(?:\d{4})?\s*", "", name, flags=re.I
    )
    return name.strip() or None


def jsonld_vat(page: Page) -> tuple[str | None, str | None]:
    """schema.org vatID / taxID and legalName from JSON-LD blocks."""
    vat_id = legal = None
    for script in page.soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (ValueError, TypeError):
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                vat_id = vat_id or node.get("vatID") or node.get("taxID")
                legal = legal or node.get("legalName")
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
    return (str(vat_id) if vat_id else None), (str(legal) if legal else None)


class PivaPresence(Check):
    meta = CheckMeta(
        id="piva_presence",
        name="VAT number (P.IVA) on website",
        description="Italian online shops must show their VAT number (P.IVA) on the website, "
        "usually in the footer. We look for it and validate its checksum.",
        category=Category.IDENTITY,
        kind=Kind.DETERMINISTIC,
        weight=2.0,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        home = await ctx.homepage()
        if not page_ok(home):
            why = f" (HTTP {home.status})" if home is not None else ""
            return self.errored(f"Could not load the homepage{why} to look for a VAT number.")
        assert home is not None
        italian = looks_italian(ctx.domain, home)

        pages = [home]
        hit = self._scan(home)
        if hit is None or not hit[0].valid:
            links = find_links(home, LEGAL_PAGE_KEYWORDS, ctx.domain, limit=6)
            for sub in await fetch_many(ctx, links):
                pages.append(sub)
                sub_hit = self._scan(sub)
                if sub_hit and (hit is None or (sub_hit[0].valid and not hit[0].valid)):
                    hit = sub_hit
                if hit and hit[0].valid:
                    break

        checked = [p.url for p in pages]
        if hit is None:
            details = [f"Pages checked: {len(checked)} (homepage and legal/contact pages)."]
            if not italian:
                return self.not_applicable(
                    "Not an Italian merchant site: a P.IVA is not required.",
                    details=details,
                    data={"piva": None, "italian": False},
                )
            brand = find_lookalike(ctx.domain, load_brands())
            if isinstance(brand, Brand):
                return self.warned(
                    60,
                    f"No VAT number found on the pages we could read ({brand.name} site).",
                    details=[
                        "This is an official domain of a well-known brand; its company details "
                        "are probably on legal pages we could not read automatically.",
                        "Italian law (DPR 633/1972, art. 35) still requires the P.IVA on the "
                        "homepage.",
                        *details,
                    ],
                    data={
                        "piva": None,
                        "italian": italian,
                        "known_brand": brand.name,
                        "pages_checked": checked,
                    },
                )
            return self.failed(
                10,
                "No VAT number (P.IVA) found on the website.",
                details=[
                    "Italian law (DPR 633/1972, art. 35) requires businesses to show their "
                    "P.IVA on their website's homepage.",
                    "Anonymous shops are a typical sign of fake stores: you would not know "
                    "who to hold accountable if the order never arrives.",
                    *details,
                ],
                evidence=[Evidence(label="Pages checked", value=str(len(checked)))],
                data={"piva": None, "italian": True, "pages_checked": checked},
            )

        cand, page, name_hint = hit
        evidence = [
            Evidence(label="VAT number", value=cand.full),
            Evidence(label="Found on", value=page.url, url=page.url),
        ]
        if name_hint:
            evidence.append(Evidence(label="Company name on site", value=name_hint))
        data = {
            "piva": cand.number if cand.valid else None,
            "country": cand.country,
            "found_on": page.url,
            "company_name_hint": name_hint,
            "italian": italian,
        }
        if not cand.valid:
            data["invalid_piva"] = cand.number
            return self.failed(
                10,
                f"The VAT number shown ({cand.full}) is not valid.",
                details=[
                    "The number fails the official checksum: it was mistyped or made up.",
                    "Fake shops often copy or invent a P.IVA to look legitimate.",
                ],
                evidence=evidence,
                data=data,
            )

        on_home = page.url == home.url
        if cand.country != "IT":
            return self.passed(
                90,
                f"EU VAT number {cand.full} found on the website.",
                details=[
                    "The merchant declares a non-Italian EU VAT number; it is checked on VIES next."
                ],
                evidence=evidence,
                data=data,
            )
        if on_home:
            return self.passed(
                100,
                f"P.IVA {cand.number} found on the homepage.",
                details=["The VAT number is clearly shown and its checksum is valid."],
                evidence=evidence,
                data=data,
            )
        return self.passed(
            80,
            f"P.IVA {cand.number} found on a secondary page.",
            details=[
                "The checksum is valid, but the law asks for the P.IVA on the homepage: "
                "here you have to look for it.",
            ],
            evidence=evidence,
            data=data,
        )

    @staticmethod
    def _scan(page: Page) -> tuple[Candidate, Page, str | None] | None:
        text = body_text(page)
        cands = find_vat_numbers(text)
        ld_vat, ld_legal = jsonld_vat(page)
        if ld_vat:
            for c in find_vat_numbers(f"VAT {ld_vat}"):
                c.pos = -1
                cands.append(c)
        if not cands:
            return None
        best = next((c for c in cands if c.valid), cands[0])
        hint = ld_legal or (company_name_near(text, best.pos) if best.pos >= 0 else None)
        return best, page, hint
