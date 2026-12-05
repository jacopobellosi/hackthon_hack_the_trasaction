"""typosquatting: is the domain a lookalike of a well-known brand?"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from rapidfuzz.distance import DamerauLevenshtein

from app.checks._sitecrawl import registrable_domain, split_domain
from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind, Status

BRANDS_FILE = Path(__file__).resolve().parent.parent / "data" / "brands.json"
LOOKALIKE_CAP = 20

# Unicode characters commonly used to impersonate latin letters (subset of
# Unicode confusables: Cyrillic, Greek, IPA, fullwidth handled by NFKD).
UNICODE_HOMOGLYPHS = {
    "а": "a",
    "в": "b",
    "е": "e",
    "ё": "e",
    "к": "k",
    "м": "m",
    "н": "h",
    "о": "o",
    "р": "p",
    "с": "c",
    "т": "t",
    "у": "y",
    "х": "x",
    "ѕ": "s",
    "і": "i",
    "ї": "i",
    "ј": "j",
    "ԁ": "d",
    "ɡ": "g",
    "һ": "h",
    "ӏ": "l",
    "ԛ": "q",
    "ԝ": "w",
    "ь": "b",
    "п": "n",
    "α": "a",
    "β": "b",
    "ε": "e",
    "ι": "i",
    "κ": "k",
    "ν": "v",
    "ο": "o",
    "ρ": "p",
    "τ": "t",
    "υ": "u",
    "χ": "x",
    "γ": "y",
    "ω": "w",
    "ɑ": "a",
    "ı": "i",
    "ȷ": "j",
    "ł": "l",
    "ø": "o",
    "đ": "d",
    "ħ": "h",
    "ŀ": "l",
}
# ASCII tricks: digits for letters and letter pairs that look like one letter
ASCII_HOMOGLYPHS = [
    ("rn", "m"),
    ("vv", "w"),
    ("cl", "d"),
    ("0", "o"),
    ("1", "l"),
    ("3", "e"),
    ("4", "a"),
    ("5", "s"),
    ("7", "t"),
    ("8", "b"),
    ("|", "l"),
]
# Brands whose name is also a common word: only exact-label / homoglyph rules apply.
GENERIC_LABELS = {"subito", "booking", "stripe", "expert", "italo", "apple"}


@dataclass(frozen=True)
class Brand:
    name: str
    domains: tuple[str, ...]
    labels: tuple[str, ...]


@dataclass
class Finding:
    brand: Brand
    technique: str
    explanation: str


@cache
def load_brands(path: Path = BRANDS_FILE) -> tuple[Brand, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    brands = []
    for b in raw["brands"]:
        domains = tuple(dict.fromkeys(registrable_domain(d.lower()) for d in b["domains"]))
        brands.append(Brand(b["name"], domains, tuple(lbl.lower() for lbl in b.get("labels", []))))
    return tuple(brands)


def decode_idn(label: str) -> str:
    if label.startswith("xn--") or ".xn--" in label:
        try:
            return ".".join(
                p.encode("ascii").decode("idna") if p.startswith("xn--") else p
                for p in label.split(".")
            )
        except UnicodeError:
            return label
    return label


def skeleton(text: str) -> str:
    """Visual skeleton: what a human would read ("аmaz0n" -> "amazon")."""
    s = "".join(UNICODE_HOMOGLYPHS.get(c, c) for c in text.lower())
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    for src, dst in ASCII_HOMOGLYPHS:
        s = s.replace(src, dst)
    return s


def typo_budget(brand_label: str) -> int:
    n = len(brand_label)
    if n >= 9:
        return 2
    if n >= 6:
        return 1
    return 0


def find_lookalike(host: str, brands: tuple[Brand, ...]) -> Finding | Brand | None:
    """Brand if `host` is an official brand domain, Finding if it is a lookalike, else None."""
    host = host.lower().rstrip(".")
    reg = registrable_domain(host)
    for b in brands:
        if reg in b.domains:
            return b

    sub, label, _suffix = split_domain(host)
    label_u = decode_idn(label)
    is_idn = label_u != label or not label_u.isascii()
    label_sk = skeleton(label_u)
    label_plain = re.sub(r"[^a-z0-9]", "", label_u)
    tokens = [t for t in re.split(r"[-_]+", label_u) if t]
    tokens_sk = [skeleton(t) for t in tokens]
    sub_tokens = [skeleton(decode_idn(t)) for t in re.split(r"[.\-_]+", sub) if t]

    for b in brands:
        for bl in b.labels:
            bl_sk = skeleton(bl)
            bl_plain = bl.replace("-", "")
            generic = bl in GENERIC_LABELS
            official = b.domains[0]
            if label_u == bl:
                return Finding(
                    b,
                    "same name, different domain ending",
                    f'Uses the name "{bl}" but is not one of {b.name}\'s official domains '
                    f"(e.g. {official}).",
                )
            if label_sk in (bl_sk, bl_plain) and label_u != bl:
                tech = (
                    "internationalised (punycode) homoglyphs" if is_idn else "lookalike characters"
                )
                return Finding(
                    b, tech, f'"{label_u}" is visually almost identical to "{bl}" ({official}).'
                )
            if generic:
                continue
            budget = typo_budget(bl)
            if budget and len(label_plain) >= 4:
                dist = DamerauLevenshtein.distance(label_sk, bl_sk)
                if 0 < dist <= budget:
                    return Finding(
                        b,
                        "typo of the brand name",
                        f'"{label_u}" differs from "{bl}" ({official}) by only '
                        f"{dist} character{'s' if dist > 1 else ''}.",
                    )
            if len(tokens) > 1 or len(bl) >= 6:
                in_tokens = bl_sk in tokens_sk or any(
                    budget and DamerauLevenshtein.distance(t, bl_sk) <= 1
                    for t in tokens_sk
                    if len(t) >= 5
                )
                in_plain = len(bl) >= 6 and bl_plain in label_sk.replace("-", "")
                if in_tokens or in_plain:
                    return Finding(
                        b,
                        "brand name plus extra words",
                        f'"{label_u}" combines the brand "{bl}" with other words, a '
                        f"common trick to look like an official {b.name} site.",
                    )
            if bl_sk in sub_tokens and len(bl) >= 4:
                return Finding(
                    b,
                    "brand name in subdomain",
                    f'"{bl}" appears in the subdomain, but the real domain is {reg}.',
                )
    return None


class Typosquatting(Check):
    meta = CheckMeta(
        id="typosquatting",
        name="Lookalike domain (typosquatting)",
        description="Detects domains imitating well-known brands: typos, lookalike characters, "
        "brand name plus extra words, or the brand name on a different domain ending.",
        category=Category.DOMAIN,
        kind=Kind.DETERMINISTIC,
        weight=1.5,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        try:
            brands = load_brands()
        except (OSError, ValueError, KeyError) as exc:
            return self.errored(f"Brand list unavailable ({type(exc).__name__}).")
        result = find_lookalike(ctx.domain, brands)
        reg = registrable_domain(ctx.domain)
        evidence = [Evidence(label="Domain", value=decode_idn(ctx.domain))]
        if decode_idn(ctx.domain) != ctx.domain:
            evidence.append(Evidence(label="Punycode form", value=ctx.domain))

        if isinstance(result, Brand):
            return self.passed(
                100,
                f"Official domain of {result.name}.",
                details=["The domain is in our list of official brand domains."],
                evidence=evidence,
                data={"lookalike": False, "official_brand": result.name},
            )
        if isinstance(result, Finding):
            b = result.brand
            return self.result(
                Status.FAIL,
                0,
                f"Lookalike of {b.name}: {result.technique}.",
                details=[
                    result.explanation,
                    "Scammers register lookalike domains to impersonate trusted brands and steal "
                    "payments or card details. Type the official address yourself.",
                ],
                evidence=[
                    *evidence,
                    Evidence(label="Imitated brand", value=b.name),
                    Evidence(
                        label="Official domain", value=b.domains[0], url=f"https://{b.domains[0]}"
                    ),
                    Evidence(label="Technique", value=result.technique),
                ],
                data={
                    "lookalike": True,
                    "brand": b.name,
                    "brand_domain": b.domains[0],
                    "technique": result.technique,
                },
                cap=LOOKALIKE_CAP,
            )
        return self.passed(
            100,
            "No lookalike of a well-known brand detected.",
            details=[
                f"{reg} was compared with {len(brands)} popular brands for typos, lookalike "
                "characters and brand-name combinations."
            ],
            evidence=evidence,
            data={"lookalike": False},
        )
