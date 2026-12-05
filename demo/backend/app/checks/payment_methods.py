"""payment_methods: which payment methods the shop offers, and are they buyer-protected?"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.checks._sitecrawl import fetch_many, find_links, fold, page_ok
from app.core.check import Check
from app.core.context import Page, ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind

PAYMENT_PAGE_KEYWORDS = [
    "pagament",
    "payment",
    "metodi-di-pagamento",
    "come-pagare",
    "checkout",
    "faq",
    "aiuto",
    "help",
    "condizioni-di-vendita",
    "condizioni-generali",
    "termini",
    "terms",
    "spedizion",
    "shipping",
]


@dataclass(frozen=True)
class Method:
    id: str
    label: str
    protected: bool  # buyer can get the money back (chargeback / provider protection)
    text: tuple[str, ...]  # regexes on folded visible text
    markup: tuple[str, ...] = ()  # substrings in raw HTML (script src, img src/alt, classes)
    context: bool = False  # only count if near payment words (and not in a refund sentence)


METHODS: tuple[Method, ...] = (
    Method(
        "card",
        "Credit/debit card",
        True,
        (
            r"\bvisa\b",
            r"\bmastercard\b",
            r"\bmaestro\b",
            r"\bamerican express\b",
            r"\bamex\b",
            r"carta di credito",
            r"carte di credito",
            r"credit card",
            r"debit card",
            r"carta di debito",
            r"(?<!ricarica )(?<!ricarica la )(?<!ricarica su )(?<!ricarica sulla )\bpostepay\b",
        ),
        ("visa.svg", "mastercard", "icon-visa", "amex.svg"),
    ),
    Method("paypal", "PayPal", True, (r"\bpaypal\b",), ("paypal.com/sdk", "paypalobjects.com")),
    Method(
        "stripe",
        "Stripe checkout",
        True,
        (r"powered by stripe", r"pagamenti? (?:con|tramite) stripe"),
        ("js.stripe.com", "checkout.stripe.com"),
    ),
    Method("apple_pay", "Apple Pay", True, (r"apple ?pay",), ("apple-pay",)),
    Method("google_pay", "Google Pay", True, (r"google ?pay", r"\bgpay\b"), ("pay.google.com",)),
    Method("amazon_pay", "Amazon Pay", True, (r"amazon ?pay",), ("payments-amazon",)),
    Method("klarna", "Klarna", True, (r"\bklarna\b",), ("klarna",)),
    Method("scalapay", "Scalapay", True, (r"\bscalapay\b",), ("scalapay",)),
    Method("satispay", "Satispay", True, (r"\bsatispay\b",), ("satispay",)),
    Method(
        "cash_on_delivery",
        "Cash on delivery",
        True,
        (r"\bcontrassegno\b", r"pagamento alla consegna", r"cash on delivery"),
        (),
    ),
    Method(
        "bank_transfer",
        "Bank transfer",
        False,
        (r"\bbonifico( bancario| istantaneo| sepa)?\b", r"bank transfer", r"wire transfer"),
        (),
        context=True,
    ),
    Method(
        "postepay_topup",
        "PostePay top-up",
        False,
        (r"ricarica (?:sulla |su |della |la )?(?:carta )?postepay", r"ricarica postepay"),
        (),
    ),
    Method(
        "crypto",
        "Cryptocurrency",
        False,
        (
            r"\bbitcoin\b",
            r"\bbtc\b",
            r"\busdt\b",
            r"\btether\b",
            r"\bethereum\b",
            r"\bcriptovalut",
            r"\bcrypto(?:currenc|valut)",
            r"\bwallet (?:address|crypto)",
        ),
        ("coinbase-commerce", "commerce.coinbase.com", "nowpayments", "bitpay.com"),
    ),
    Method(
        "money_transfer",
        "Money transfer (Western Union / MoneyGram)",
        False,
        (r"western union", r"\bmoneygram\b", r"\bria money\b"),
        (),
    ),
    Method(
        "gift_card",
        "Gift card as payment",
        False,
        (
            r"paga(?:re|mento)? (?:con|tramite) (?:gift ?card|buoni? regalo|carte regalo)",
            r"pay (?:with|by) gift ?cards?",
        ),
        (),
    ),
)
PAYMENT_CONTEXT_RE = re.compile(
    r"pagament|pagare|\bpaga\b|metodi|payment|\bpay\b|accettiamo|accept"
)
REFUND_CONTEXT_RE = re.compile(r"rimbors|refund|reso|resi\b|recesso|restitu")
CONTEXT_WINDOW = 150


def _snippet(text: str, start: int, end: int, pad: int = 60) -> str:
    return " ".join(text[max(0, start - pad) : end + pad].split())


def detect_methods(page: Page) -> dict[str, str]:
    """method id -> short evidence snippet, for one page."""
    text = fold(page.text)
    html = page.html.lower()
    found: dict[str, str] = {}
    for m in METHODS:
        for pattern in m.text:
            for hit in re.finditer(pattern, text):
                if m.context:
                    window = text[max(0, hit.start() - CONTEXT_WINDOW) : hit.end() + CONTEXT_WINDOW]
                    near = text[max(0, hit.start() - 60) : hit.end() + 60]
                    if not PAYMENT_CONTEXT_RE.search(window) or REFUND_CONTEXT_RE.search(near):
                        continue
                found[m.id] = _snippet(text, hit.start(), hit.end())
                break
            if m.id in found:
                break
        if m.id not in found:
            for marker in m.markup:
                if marker in html:
                    found[m.id] = f'page markup references "{marker}"'
                    break
    return found


class PaymentMethods(Check):
    meta = CheckMeta(
        id="payment_methods",
        name="Payment methods",
        description="Detects the payment methods offered. Cards, PayPal and similar let you get "
        "your money back; bank transfers, crypto or PostePay top-ups do not.",
        category=Category.PAYMENTS,
        kind=Kind.DETERMINISTIC,
        weight=1.5,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        home = await ctx.homepage()
        if not page_ok(home):
            why = f" (HTTP {home.status})" if home is not None else ""
            return self.errored(f"Could not load the homepage{why} to look for payment methods.")
        assert home is not None
        found: dict[str, tuple[str, str]] = {}  # id -> (page url, snippet)
        pages = [home]
        links = find_links(home, PAYMENT_PAGE_KEYWORDS, ctx.domain, limit=5)
        pages += await fetch_many(ctx, links)
        for page in pages:
            for mid, snip in detect_methods(page).items():
                found.setdefault(mid, (page.url, snip))

        by_id = {m.id: m for m in METHODS}
        protected = [mid for mid in found if by_id[mid].protected]
        risky = [mid for mid in found if not by_id[mid].protected]
        evidence = [
            Evidence(
                label=by_id[mid].label,
                value=("buyer-protected" if by_id[mid].protected else "irreversible")
                + f' · "{snip[:90]}"',
                url=url,
            )
            for mid, (url, snip) in found.items()
        ]
        data = {
            "methods": list(found),
            "protected": protected,
            "irreversible": risky,
            "pages_checked": [p.url for p in pages],
        }
        labels = lambda ids: ", ".join(by_id[i].label for i in ids)  # noqa: E731

        if not found:
            return self.warned(
                60,
                "No payment methods disclosed on the public pages.",
                details=[
                    "Shops must tell you how you can pay before checkout. Check that card or "
                    "PayPal are offered before entering your details.",
                    f"Pages checked: {len(pages)}.",
                ],
                data=data,
            )
        if risky and not protected:
            return self.failed(
                15,
                f"Only irreversible payment methods: {labels(risky)}.",
                details=[
                    "Bank transfers, crypto, PostePay top-ups and money transfers cannot be "
                    "reversed: if the goods never arrive, your money is gone.",
                    "Fake shops typically accept only these methods.",
                ],
                evidence=evidence,
                data=data,
            )
        if risky:
            return self.passed(
                85,
                f"Buyer-protected payments available ({labels(protected)}), also {labels(risky)}.",
                details=[
                    "Prefer the protected methods: card and PayPal payments can be disputed, "
                    f"{labels(risky).lower()} cannot.",
                    "Some fake shops show card logos but then ask for a bank transfer at checkout.",
                ],
                evidence=evidence,
                data=data,
            )
        return self.passed(
            100,
            f"Buyer-protected payment methods: {labels(protected)}.",
            details=[
                "Cards, PayPal and similar services let you dispute a charge if the order "
                "never arrives."
            ],
            evidence=evidence,
            data=data,
        )
