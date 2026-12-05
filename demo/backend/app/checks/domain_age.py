"""domain_age: how long ago the domain was registered (RDAP, NIC.it WHOIS, crt.sh)."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime

import httpx

from app.checks._sitecrawl import registrable_domain, split_domain
from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind

IANA_BOOTSTRAP = "https://data.iana.org/rdap/dns.json"
CRTSH_URL = "https://crt.sh/"
# ccTLDs without RDAP that answer on classic WHOIS (port 43)
WHOIS_SERVERS = {"it": "whois.nic.it", "eu": "whois.eu"}
WHOIS_CREATED_RE = re.compile(
    r"^\s*(?:Created|Creation Date|Registered on|Registration Time|created)\s*:\s*(\S+(?:\s\d{2}:\d{2}:\d{2})?)",
    re.IGNORECASE | re.MULTILINE,
)
WHOIS_REGISTRAR_RE = re.compile(r"^Registrar\s*\n\s*Organization:\s*(.+)$", re.MULTILINE)
WHOIS_REGISTRANT_RE = re.compile(r"^Registrant\s*\n\s*Organization:\s*(.+)$", re.MULTILINE)

_bootstrap_cache: dict[str, str] = {}
_bootstrap_lock = asyncio.Lock()


def parse_date(value: str) -> datetime | None:
    value = value.strip()
    for fmt in (
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=UTC)
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


async def rdap_base_for(http: httpx.AsyncClient, tld: str) -> str | None:
    async with _bootstrap_lock:
        if not _bootstrap_cache:
            r = await http.get(IANA_BOOTSTRAP)
            r.raise_for_status()
            for tlds, urls in r.json().get("services", []):
                base = next((u for u in urls if u.startswith("https")), urls[0] if urls else None)
                for t in tlds:
                    if base:
                        _bootstrap_cache[t.lower()] = base if base.endswith("/") else base + "/"
            _bootstrap_cache.setdefault("__loaded__", "")
    return _bootstrap_cache.get(tld.lower())


async def rdap_lookup(http: httpx.AsyncClient, domain: str) -> dict | None:
    """{created, registrar} from RDAP, None if the TLD has no RDAP service."""
    tld = domain.rsplit(".", 1)[-1]
    base = await rdap_base_for(http, tld)
    if not base:
        return None
    r = await http.get(f"{base}domain/{domain}", headers={"Accept": "application/rdap+json"})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    body = r.json()
    created = None
    for ev in body.get("events", []):
        if ev.get("eventAction") == "registration" and ev.get("eventDate"):
            created = parse_date(ev["eventDate"])
    if created is None:
        return None
    registrar = None
    for ent in body.get("entities", []):
        if "registrar" in (ent.get("roles") or []):
            for item in (ent.get("vcardArray") or [None, []])[1]:
                if item and item[0] == "fn":
                    registrar = item[3]
    return {
        "created": created,
        "registrar": registrar,
        "source": "rdap",
        "source_url": f"{base}domain/{domain}",
    }


async def whois_query(server: str, query: str, timeout: float = 8.0) -> str:
    """Raw WHOIS over TCP/43 (monkeypatched in tests)."""
    reader, writer = await asyncio.wait_for(asyncio.open_connection(server, 43), timeout)
    try:
        writer.write(f"{query}\r\n".encode())
        await writer.drain()
        data = await asyncio.wait_for(reader.read(-1), timeout)
    finally:
        writer.close()
    return data.decode("utf-8", errors="replace")


def parse_whois(text: str) -> dict | None:
    m = WHOIS_CREATED_RE.search(text)  # first "Created:" belongs to the domain block
    if not m:
        return None
    created = parse_date(m.group(1))
    if created is None:
        return None
    registrar = WHOIS_REGISTRAR_RE.search(text)
    registrant = WHOIS_REGISTRANT_RE.search(text)
    return {
        "created": created,
        "registrar": registrar.group(1).strip() if registrar else None,
        "registrant": registrant.group(1).strip() if registrant else None,
        "source": "whois",
    }


async def crtsh_first_cert(http: httpx.AsyncClient, domain: str) -> dict | None:
    r = await http.get(CRTSH_URL, params={"q": domain, "output": "json"}, timeout=20.0)
    r.raise_for_status()
    dates = [parse_date(c.get("not_before", "")) for c in r.json() or []]
    dates = [d for d in dates if d]
    if not dates:
        return None
    return {"created": min(dates), "source": "crt.sh", "source_url": f"https://crt.sh/?q={domain}"}


def score_for(age_days: int) -> tuple[str, int]:
    if age_days < 30:
        return "fail", 5
    if age_days < 182:
        return "warn", 30
    if age_days < 365:
        return "warn", 60
    if age_days < 730:
        return "pass", 80
    if age_days < 1825:
        return "pass", 90
    return "pass", 100


def human_age(days: int) -> str:
    if days < 60:
        return f"{days} days"
    if days < 730:
        return f"{days // 30} months"
    return f"{days // 365} years"


class DomainAge(Check):
    meta = CheckMeta(
        id="domain_age",
        name="Domain age",
        description="When the domain was registered. Fake shops are usually created a few "
        "weeks before they start selling.",
        category=Category.DOMAIN,
        kind=Kind.DETERMINISTIC,
        weight=1.5,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        domain = registrable_domain(ctx.domain)
        tld = split_domain(ctx.domain)[2].rsplit(".", 1)[-1]
        info: dict | None = None
        notes: list[str] = []

        try:
            info = await rdap_lookup(ctx.http, domain)
        except (httpx.HTTPError, ValueError) as exc:
            notes.append(f"RDAP lookup failed ({type(exc).__name__}).")
        if info is None and tld in WHOIS_SERVERS:
            try:
                info = parse_whois(await whois_query(WHOIS_SERVERS[tld], domain))
            except (OSError, TimeoutError, UnicodeError) as exc:
                notes.append(f"WHOIS lookup failed ({type(exc).__name__}).")
        if info is None:
            try:
                info = await crtsh_first_cert(ctx.http, domain)
            except (httpx.HTTPError, ValueError) as exc:
                notes.append(f"Certificate log lookup failed ({type(exc).__name__}).")
        if info is None:
            return self.errored(
                f"Could not determine when {domain} was registered.",
                details=notes or ["No registry or certificate data available."],
            )

        created: datetime = info["created"]
        age_days = max(0, (datetime.now(UTC) - created).days)
        status, score = score_for(age_days)
        from_cert = info["source"] == "crt.sh"
        what = "first TLS certificate issued" if from_cert else "registered"
        when = created.date().isoformat()

        evidence = [
            Evidence(label="Domain", value=domain),
            Evidence(
                label="First certificate" if from_cert else "Registered on",
                value=when,
                url=info.get("source_url"),
            ),
            Evidence(label="Age", value=human_age(age_days)),
            Evidence(
                label="Source",
                value={
                    "rdap": "RDAP registry",
                    "whois": "Registry WHOIS",
                    "crt.sh": "Certificate Transparency (crt.sh)",
                }[info["source"]],
            ),
        ]
        if info.get("registrar"):
            evidence.append(Evidence(label="Registrar", value=info["registrar"]))
        if info.get("registrant"):
            evidence.append(Evidence(label="Registrant", value=info["registrant"]))
        details = [*notes]
        if from_cert:
            details.append(
                "Registration date unavailable: the oldest TLS certificate is used as a "
                "lower bound (the domain is at least this old)."
            )
        data = {
            "domain": domain,
            "created": created.isoformat(),
            "age_days": age_days,
            "source": info["source"],
            "registrar": info.get("registrar"),
            "registrant": info.get("registrant"),
        }

        if status == "fail":
            return self.failed(
                score,
                f"Domain {what} only {human_age(age_days)} ago ({when}).",
                details=[
                    "Most fake shops live only a few weeks: a brand-new domain is a strong "
                    "warning sign, especially with too-good-to-be-true prices.",
                    *details,
                ],
                evidence=evidence,
                data=data,
            )
        if status == "warn":
            return self.warned(
                score,
                f"Young domain: {what} {human_age(age_days)} ago ({when}).",
                details=[
                    "Established shops usually have domains several years old; be careful "
                    "with recently created ones.",
                    *details,
                ],
                evidence=evidence,
                data=data,
            )
        return self.passed(
            score,
            f"Domain {what} {human_age(age_days)} ago ({when}).",
            details=[
                "A long-lived domain is a good sign: scam shops rarely last that long.",
                *details,
            ],
            evidence=evidence,
            data=data,
        )
