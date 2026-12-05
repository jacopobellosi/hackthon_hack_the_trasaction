"""Verification of Payee (IBAN holder name check). OWNER: checks agent.

Interface (agreed):
  class PayeeVerifier(Protocol):
      async def verify(self, iban: str, expected_name: str) -> PayeeResult

  PayeeResult: match in {"match", "close_match", "no_match", "not_found"},
               holder_name: str | None, source: "obp" | "mock"

  * ObpPayeeVerifier – Open Bank Project sandbox, used when OBP_* creds are set
  * MockPayeeVerifier – seeded table in app/data/mock_ibans.json (demo fallback)
  * get_payee_verifier(settings, http) picks one; OBP errors fall back to the mock.

In the real world Verification of Payee (EU Instant Payments Regulation, mandatory
since 9 October 2025) is performed by the payer's bank, which asks the payee's
bank whether the name matches the IBAN. Here OBP plays the payee's bank.

OBP flow (best effort, see https://apisandbox.openbankproject.com resource docs):
  1. POST {base}/my/logins/direct with header
     `DirectLogin: username="..",password="..",consumer_key=".."` -> {"token"}
  2. POST {base}/obp/v4.0.0/management/accounts/account-routing-query
     body {"account_routing": {"scheme": "IBAN", "address": "<IBAN>"}}
     header `DirectLogin: token="<token>"` -> account; holder name taken from an
     account attribute HOLDER_NAME, else the account label, else owners[0].display_name
  Any error / no account -> the mock table is consulted instead (source "mock").
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Literal, Protocol

import httpx
from rapidfuzz import fuzz

from app.config import Settings

log = logging.getLogger(__name__)

MatchResult = Literal["match", "close_match", "no_match", "not_found"]
Source = Literal["obp", "mock"]

MOCK_FILE = Path(__file__).resolve().parent.parent / "data" / "mock_ibans.json"

MATCH_THRESHOLD = 95  # token_sort_ratio on normalised names
CLOSE_THRESHOLD = 75

# Legal-form and filler tokens removed before comparing names (after folding to
# lowercase ascii and stripping punctuation, so "S.r.l." became "s r l").
_LEGAL_PATTERNS = [
    r"s r l s",
    r"s r l",
    r"srls",
    r"srl",
    r"s p a",
    r"spa",
    r"s n c",
    r"snc",
    r"s a s",
    r"sas",
    r"s a p a",
    r"sapa",
    r"s c a r l",
    r"scarl",
    r"s c r l",
    r"soc coop",
    r"societa cooperativa",
    r"societa a responsabilita limitata semplificata",
    r"societa a responsabilita limitata",
    r"societa per azioni",
    r"societa in nome collettivo",
    r"societa in accomandita semplice",
    r"societa",
    r"soc",
    r"a socio unico",
    r"con socio unico",
    r"unipersonale",
    r"in liquidazione",
    r"gmbh",
    r"ag",
    r"se",
    r"ltd",
    r"limited",
    r"plc",
    r"inc",
    r"llc",
    r"corp",
    r"co",
    r"bv",
    r"b v",
    r"nv",
    r"n v",
    r"sa",
    r"s a",
    r"sl",
    r"s l",
    r"sarl",
    r"ditta",
    r"impresa individuale",
]
_LEGAL_RE = re.compile(r"\b(?:" + "|".join(sorted(_LEGAL_PATTERNS, key=len, reverse=True)) + r")\b")


def normalize_name(name: str) -> str:
    """'ROSSI MODA S.R.L. a socio unico' -> 'rossi moda'."""
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", " e ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = _LEGAL_RE.sub(" ", s)
    return " ".join(s.split())


def name_similarity(a: str, b: str) -> tuple[int, int]:
    """(token_sort_ratio, token_set_ratio) between normalised names, 0-100."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0, 0
    return round(fuzz.token_sort_ratio(na, nb)), round(fuzz.token_set_ratio(na, nb))


def classify_match(expected: str, actual: str) -> tuple[MatchResult, int]:
    """EPC-style VoP outcome and the similarity used to decide it."""
    sort_r, set_r = name_similarity(expected, actual)
    if sort_r >= MATCH_THRESHOLD:
        return "match", sort_r
    if sort_r >= CLOSE_THRESHOLD or set_r >= 90:
        return "close_match", sort_r
    return "no_match", sort_r


def compact_iban(iban: str) -> str:
    return re.sub(r"\s+", "", iban).upper()


@dataclass
class PayeeResult:
    match: MatchResult
    holder_name: str | None
    source: Source
    similarity: int | None = None
    notes: list[str] = field(default_factory=list)


class PayeeVerifier(Protocol):
    async def verify(self, iban: str, expected_name: str) -> PayeeResult: ...


def _result(holder: str | None, expected: str, source: Source, notes: list[str]) -> PayeeResult:
    if holder is None:
        return PayeeResult("not_found", None, source, None, notes)
    match, sim = classify_match(expected, holder)
    return PayeeResult(match, holder, source, sim, notes)


@cache
def load_mock_table(path: Path = MOCK_FILE) -> dict[str, str]:
    """IBAN -> holder name from the synthetic seed file."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.exception("cannot read mock IBAN table %s", path)
        return {}
    return {compact_iban(e["iban"]): e["holder_name"] for e in raw.get("accounts", [])}


class MockPayeeVerifier:
    """Seeded local table (synthetic, checksum-valid test IBANs)."""

    def __init__(self, table: dict[str, str] | None = None) -> None:
        self._table = table if table is not None else load_mock_table()

    async def verify(self, iban: str, expected_name: str) -> PayeeResult:
        return self.lookup(iban, expected_name, [])

    def lookup(self, iban: str, expected_name: str, notes: list[str]) -> PayeeResult:
        holder = self._table.get(compact_iban(iban))
        return _result(holder, expected_name, "mock", notes)


HOLDER_ATTRIBUTE_NAMES = {"holder_name", "account_holder", "holder", "ragione_sociale"}


def extract_holder(account: dict) -> str | None:
    """Holder name from an OBP account: HOLDER_NAME attribute > label > first owner."""
    for attr in account.get("account_attributes") or []:
        if str(attr.get("name", "")).lower() in HOLDER_ATTRIBUTE_NAMES and attr.get("value"):
            return str(attr["value"])
    if account.get("label"):
        return str(account["label"])
    for owner in account.get("owners") or []:
        if (owner or {}).get("display_name"):
            return str(owner["display_name"])
    return None


class ObpError(RuntimeError):
    pass


class ObpPayeeVerifier:
    """Open Bank Project sandbox adapter (DirectLogin). Falls back to the mock."""

    def __init__(
        self, http: httpx.AsyncClient, settings: Settings, fallback: MockPayeeVerifier | None = None
    ) -> None:
        self._http = http
        self._base = settings.obp_base_url.rstrip("/")
        self._username = settings.obp_username or ""
        self._password = settings.obp_password or ""
        self._consumer_key = settings.obp_consumer_key or ""
        self._fallback = fallback or MockPayeeVerifier()
        self._token: str | None = None

    async def _login(self) -> str:
        if self._token:
            return self._token
        header = (
            f'username="{self._username}",password="{self._password}",'
            f'consumer_key="{self._consumer_key}"'
        )
        r = await self._http.post(
            f"{self._base}/my/logins/direct",
            headers={"DirectLogin": header, "Content-Type": "application/json"},
        )
        if r.status_code not in (200, 201):
            raise ObpError(f"DirectLogin failed (HTTP {r.status_code})")
        token = r.json().get("token")
        if not token:
            raise ObpError("DirectLogin returned no token")
        self._token = token
        return token

    async def holder_name(self, iban: str) -> str | None:
        """Account holder for `iban` in the OBP sandbox, None if no such account."""
        token = await self._login()
        r = await self._http.post(
            f"{self._base}/obp/v4.0.0/management/accounts/account-routing-query",
            headers={"DirectLogin": f'token="{token}"', "Content-Type": "application/json"},
            json={"account_routing": {"scheme": "IBAN", "address": compact_iban(iban)}},
        )
        if r.status_code == 404:
            return None
        if r.status_code >= 400:
            raise ObpError(f"account-routing-query failed (HTTP {r.status_code})")
        return extract_holder(r.json())

    async def verify(self, iban: str, expected_name: str) -> PayeeResult:
        try:
            holder = await self.holder_name(iban)
        except (httpx.HTTPError, ObpError, ValueError) as exc:
            log.warning("OBP payee lookup failed, using mock: %s", exc)
            return self._fallback.lookup(
                iban,
                expected_name,
                [f"Open Bank Project sandbox unavailable ({exc}); used local mock."],
            )
        if holder is None:
            return self._fallback.lookup(
                iban,
                expected_name,
                ["IBAN not found in the Open Bank Project sandbox; used local mock."],
            )
        return _result(holder, expected_name, "obp", [])


def obp_configured(settings: Settings) -> bool:
    return bool(settings.obp_username and settings.obp_password and settings.obp_consumer_key)


def get_payee_verifier(settings: Settings, http: httpx.AsyncClient) -> PayeeVerifier:
    if obp_configured(settings):
        return ObpPayeeVerifier(http, settings)
    return MockPayeeVerifier()
