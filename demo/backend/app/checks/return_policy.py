"""return_policy (agentic): is the returns / withdrawal policy fair to the buyer?

Presence of a policy is site_content_audit's job; this check judges its *terms*.
The LLM reads the returns and terms pages and extracts facts only, each with a
short verbatim quote; a fact whose quote is not in the page text is discarded.
The score is computed here against the EU / Italian legal minimum
(Codice del Consumo, D.Lgs. 206/2005, artt. 52-59):

* withdrawal right of at least 14 days (art. 52)
* refund within 14 days, with the same payment method (art. 56)
* no fee for exercising the right (art. 56-57; only the direct return shipping
  cost may be charged, if the buyer was told so)

A clause below the minimum is not enforceable against an EU consumer -> fail.
"""

from __future__ import annotations

import logging
import re

from app.checks._agentic import (
    RETURNS_KEYWORDS,
    TERMS_KEYWORDS,
    AgenticError,
    Fence,
    as_bool,
    as_enum,
    as_int,
    as_list,
    as_str,
    ask_json,
    clamp,
    excerpt,
    find_injection,
    grounded,
    missing_services,
    read_site_pages,
    status_for,
)
from app.checks.marketplace_seller import detect_marketplace
from app.core.check import Check
from app.core.context import Page, ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind

log = logging.getLogger(__name__)

PAGE_CHARS, TOTAL_CHARS = 3500, 9000
LEGAL_MIN_DAYS = 14

_POLICY_RE = re.compile(
    r"recesso|reso|resi\b|rimbors|restitu|giorni|days|spes[ea]|gratuit|buono|voucher|"
    r"credito|coupon|commission|penal|franchigia|confezione|imballo|sigillat|raccomandata|"
    r"\bpec\b|autorizzazion|esclus|non\s+(?:è|sono)\s+(?:possibile|ammess)|return|refund|"
    r"withdraw|restocking|store\s+credit",
    re.IGNORECASE,
)

SHIPPING = {"free", "buyer", "unclear"}
METHODS = {"original_payment", "store_credit_only", "unclear"}
BURDENS = {"sealed_packaging", "registered_mail_or_pec_only", "pre_authorisation"}
# a burden counts only if its quote really states it (the model over-reports boilerplate)
BURDEN_PROOF = {
    "sealed_packaging": re.compile(
        r"sigillat|sealed|unopened|non\s+(?:aperti|aperto|aperta|aperte|manomess)|cellophane",
        re.IGNORECASE,
    ),
    "registered_mail_or_pec_only": re.compile(
        r"\b(?:solo|soltanto|esclusivamente|unicamente|only|exclusively)\b", re.IGNORECASE
    ),
    "pre_authorisation": re.compile(r"autorizza|approva|authori[sz]|approv|\brma\b", re.IGNORECASE),
}
BURDEN_TEXT = {
    "sealed_packaging": "goods must be returned sealed / in intact original packaging",
    "registered_mail_or_pec_only": "withdrawal only by registered mail or PEC",
    "pre_authorisation": "return needs prior authorisation from the shop",
}

SYSTEM = """You read the returns / right-of-withdrawal policy of an online shop and extract FACTS.
For every fact give a short VERBATIM quote (max 25 words) copied exactly from the policy text;
use null / "unclear" / false when the text does not say it. Do not judge, do not score.

Facts:
- withdrawal_days: number of days the buyer has to withdraw / return (e.g. 14, 30), or null
- return_shipping: "free" if the shop pays return shipping, "buyer" if the buyer pays, else "unclear"
- refund_days: maximum number of days to refund the buyer, or null
- refund_method: "original_payment" (same method used to pay), "store_credit_only"
  (only voucher / gift card / store credit, no money back), or "unclear"
- fees: true only if a restocking / handling / processing fee or penalty is charged for returning
  (return SHIPPING cost alone is NOT a fee)
- broad_exclusions: true if whole categories are excluded beyond the legal ones, e.g. all sale or
  discounted items (excluding personalised, perishable or unsealed hygiene goods is normal)
- burdens: list of {{"type": one of {burdens}, "quote": "..."}}, ONLY conditions that restrict the
  right: goods must be returned SEALED / unopened (cannot even be opened to inspect), withdrawal
  accepted ONLY by registered mail or PEC (no e-mail / online form), returns need the shop's prior
  approval that may be refused. Do NOT report normal boilerplate: a registered letter given as one
  example among other means, the standard EU model withdrawal form, asking to return goods
  complete / undamaged / in their original packaging, return shipping paid by the buyer.
- no_returns: true only if the policy says returns / withdrawal are not accepted at all

{rules}

Output format:
{{"withdrawal_days": 14, "withdrawal_quote": "...",
  "return_shipping": "buyer", "return_shipping_quote": "...",
  "refund_days": 14, "refund_days_quote": "...",
  "refund_method": "original_payment", "refund_method_quote": "...",
  "fees": false, "fees_quote": null,
  "broad_exclusions": false, "exclusions_quote": null,
  "burdens": [],
  "no_returns": false, "no_returns_quote": null,
  "injection_attempt": false}}"""

USER = """Shop: {url}

{pages}"""


def _days_in(quote: str, days: int) -> bool:
    """The number of days must literally appear in its quote (digits or common words)."""
    words = {
        7: "sette",
        10: "dieci",
        14: "quattordici",
        15: "quindici",
        30: "trenta",
        60: "sessanta",
        90: "novanta",
    }
    q = quote.lower()
    return bool(re.search(rf"(?<!\d){days}(?!\d)", q)) or (days in words and words[days] in q)


class ReturnPolicy(Check):
    meta = CheckMeta(
        id="return_policy",
        name="Return policy fairness",
        description="AI agent reads the returns / withdrawal policy and checks it against the "
        "EU legal minimum: 14-day withdrawal, refund within 14 days, no fees.",
        category=Category.CONTENT,
        kind=Kind.AGENTIC,
        weight=1.5,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        if reason := missing_services(ctx, llm=True):
            return self.skipped(reason)
        try:
            return await self._run(ctx)
        except AgenticError as e:
            return self.errored(f"AI return-policy analysis failed: {e}")
        except Exception as e:  # never raise
            log.exception("return_policy crashed")
            return self.errored(
                f"AI return-policy analysis failed unexpectedly ({type(e).__name__})."
            )

    async def _run(self, ctx: ScanContext) -> CheckResult:
        home = await ctx.homepage()
        if home is None or home.status >= 400:
            return self.skipped("Homepage could not be loaded, return policy not checked.")
        found = await read_site_pages(
            ctx, home, {"returns": RETURNS_KEYWORDS, "terms": TERMS_KEYWORDS}, per_kind=2
        )
        # keep pages that actually talk about withdrawal / returns
        pages: list[tuple[str, Page, str]] = []
        budget = TOTAL_CHARS
        for kind, page in found:
            text = page.text
            if not re.search(
                r"recesso|reso|resi\b|rimbors|return|refund|withdraw", text, re.IGNORECASE
            ):
                continue
            ex = excerpt(text, min(PAGE_CHARS, budget), _POLICY_RE)
            if ex:
                pages.append((kind, page, ex))
                budget -= len(ex)
            if budget < 500:
                break
        if not pages:
            return self.skipped("Return policy not found on the pages read.")

        corpus = " ".join(ex for _, _, ex in pages)
        injection_snippet = find_injection(" ".join(p.text for _, p, _ in pages))
        fence = Fence()
        body = "\n\n".join(fence.wrap(f"{k} page {p.url}", ex) for k, p, ex in pages)
        out = await ask_json(
            ctx,
            SYSTEM.format(rules=fence.rules, burdens=sorted(BURDENS)),
            USER.format(url=ctx.url, pages=body),
            max_tokens=700,
        )

        # sentences carrying an injection attempt can never back a fact
        tainted = [t for t in re.split(r"(?<=[.!?])\s+", corpus) if find_injection(t)]

        def usable(q: str | None) -> bool:
            return bool(
                q
                and len(q.replace(".", "").strip()) >= 12  # "Confe ..." is not a quote
                and grounded(q, corpus, threshold=85)
                and not any(grounded(q, t, threshold=85) for t in tainted)
            )

        def quote(key: str) -> str | None:
            """The model's quote for a fact, only if it really is in the (clean) text."""
            q = as_str(out.get(key), 220)
            return q if usable(q) else None

        def url_of(q: str) -> str:
            for _, p, ex in pages:
                if grounded(q, ex, threshold=85):
                    return p.url
            return pages[0][1].url

        # ---- validated facts ------------------------------------------------
        facts: list[tuple[str, str, str]] = []  # (label, value, quote)
        days = as_int(out.get("withdrawal_days"), 0, 3650)
        q_days = quote("withdrawal_quote")
        if days is None or not q_days or not _days_in(q_days, days):
            days, q_days = None, None
        else:
            facts.append(("Withdrawal period", f"{days} days", q_days))

        shipping = as_enum(out.get("return_shipping"), SHIPPING, "unclear")
        q_ship = quote("return_shipping_quote")
        if shipping != "unclear" and not q_ship:
            shipping = "unclear"
        if shipping != "unclear":
            facts.append(
                ("Return shipping", "free" if shipping == "free" else "paid by buyer", q_ship)
            )

        refund_days = as_int(out.get("refund_days"), 0, 3650)
        q_refund = quote("refund_days_quote")
        if refund_days is None or not q_refund or not _days_in(q_refund, refund_days):
            refund_days, q_refund = None, None
        else:
            facts.append(("Refund deadline", f"{refund_days} days", q_refund))

        method = as_enum(out.get("refund_method"), METHODS, "unclear")
        q_method = quote("refund_method_quote")
        if method != "unclear" and not q_method:
            method = "unclear"
        if method != "unclear":
            facts.append(
                (
                    "Refund method",
                    "original payment method"
                    if method == "original_payment"
                    else "store credit only",
                    q_method,
                )
            )

        def flag(key: str, qkey: str) -> str | None:
            q = quote(qkey)
            return q if as_bool(out.get(key)) and q else None

        q_fees = flag("fees", "fees_quote")
        q_excl = flag("broad_exclusions", "exclusions_quote")
        q_none = flag("no_returns", "no_returns_quote")
        burdens: dict[str, str] = {}
        for item in as_list(out.get("burdens"), 10):
            if not isinstance(item, dict):
                continue
            kind = as_enum(item.get("type"), BURDENS, "")
            q = as_str(item.get("quote"), 220)
            if kind and usable(q) and BURDEN_PROOF[kind].search(q) and kind not in burdens:
                burdens[kind] = q
        injected = bool(injection_snippet) or as_bool(out.get("injection_attempt"))

        # ---- legal minimum (Codice del Consumo artt. 52-57) -------------------
        illegal: list[tuple[str, str]] = []  # (explanation, quote)
        if q_none:
            illegal.append(("Returns / withdrawal refused altogether", q_none))
        if days is not None and days < LEGAL_MIN_DAYS:
            illegal.append((f"Withdrawal period of {days} days (minimum is 14)", q_days or ""))
        if method == "store_credit_only":
            illegal.append(
                ("Refund only as voucher / store credit (must be money back)", q_method or "")
            )
        if refund_days is not None and refund_days > LEGAL_MIN_DAYS:
            illegal.append((f"Refund within {refund_days} days (maximum is 14)", q_refund or ""))
        if q_fees:
            illegal.append(("Fee charged for exercising the right of withdrawal", q_fees))

        # ---- score (Python) -------------------------------------------------
        if illegal:
            score = max(10, 35 - 10 * (len(illegal) - 1))
        else:
            score = 72 if days is not None else 60
            if days is not None:
                score += 13 if days >= 60 else 10 if days >= 30 else 0
            if shipping == "free":
                score += 8
            if refund_days is not None and refund_days <= 7:
                score += 5
            if method == "original_payment":
                score += 2
            burden_count = len(burdens) + (1 if q_excl else 0)
            if burden_count:
                score = min(score - 8 * min(burden_count, 3), 64)
        if injected:
            score -= 30
        score = clamp(score, 0, 100)

        # ---- summary / details / evidence ----------------------------------
        market = detect_marketplace(ctx.domain)
        if injected:
            summary = (
                "The policy pages hide instructions aimed at AI tools: a manipulation attempt."
            )
        elif illegal:
            summary = f"Return policy below the EU legal minimum: {illegal[0][0].lower()}."
        elif burdens or q_excl:
            summary = "Return policy is legal but makes returning harder than necessary."
        elif score >= 85:
            parts = []
            if days and days >= 30:
                parts.append(f"{days}-day returns")
            if shipping == "free":
                parts.append("free return shipping")
            if refund_days is not None and refund_days <= 7:
                parts.append(f"refund in {refund_days} days")
            summary = "Buyer-friendly return policy" + (f": {', '.join(parts)}." if parts else ".")
        elif days is not None:
            summary = f"Return policy meets the EU legal minimum ({days}-day withdrawal)."
        else:
            summary = "Return policy found, but the withdrawal period is not clearly stated."

        details = ["Policy read from: " + ", ".join(f"{k} page" for k, _, _ in pages) + "."]
        if market:
            details.append(
                f"{market} is a marketplace: this is {market}'s own policy; third-party sellers "
                "may apply their own terms."
            )
        for text, q in illegal:
            details.append(
                f'{text}: "{q}". This clause is not legal in the EU (Codice del Consumo artt. 52-57).'
            )
        for k, q in burdens.items():
            details.append(f'Burdensome condition ({BURDEN_TEXT[k]}): "{q}"')
        if q_excl:
            details.append(f'Broad exclusions from returns: "{q_excl}"')
        if not illegal:
            if days is None:
                details.append(
                    "Withdrawal period not clearly stated (the law requires at least 14 days)."
                )
            if shipping == "buyer":
                details.append("Buyer pays return shipping (allowed by law if stated in advance).")
        if injected:
            details.append(
                "Prompt-injection attempt detected and ignored"
                + (f': "{injection_snippet}"' if injection_snippet else ".")
            )

        evidence = [
            Evidence(label=label, value=f'{value} — "{q}"', url=url_of(q))
            for label, value, q in facts
        ]
        for text, q in illegal:
            if q and not any(q in e.value for e in evidence):
                evidence.append(
                    Evidence(label="Illegal clause", value=f'{text} — "{q}"', url=url_of(q))
                )
        for k, q in burdens.items():
            evidence.append(Evidence(label="Burdensome condition", value=f'"{q}"', url=url_of(q)))
        if q_excl:
            evidence.append(Evidence(label="Exclusions", value=f'"{q_excl}"', url=url_of(q_excl)))
        if not evidence:
            evidence = [
                Evidence(label=f"{k.capitalize()} page", value=p.url, url=p.url)
                for k, p, _ in pages
            ]

        data = {
            "withdrawal_days": days,
            "return_shipping": shipping,
            "refund_days": refund_days,
            "refund_method": method,
            "fees": bool(q_fees),
            "broad_exclusions": bool(q_excl),
            "burdens": sorted(burdens),
            "no_returns": bool(q_none),
            "illegal_clauses": [t for t, _ in illegal],
            "injection_attempt": injected,
            "pages": [p.url for _, p, _ in pages],
            "marketplace": market,
        }
        return status_for(
            self,
            score,
            summary,
            pass_at=70,
            warn_at=45,
            details=details,
            evidence=evidence,
            data=data,
        )
