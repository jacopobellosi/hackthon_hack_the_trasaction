"""urlhaus: abuse.ch URLhaus malware-distribution blacklist (host lookup)."""

from __future__ import annotations

import httpx

from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind, Status

API_URL = "https://urlhaus-api.abuse.ch/v1/host/"
LISTED_CAP = 10
# Spamhaus DBL / SURBL verdicts reported by URLhaus that mean "malicious domain"
BAD_BLOCKLIST_VALUES = ("phishing", "malware", "botnet", "spammer", "listed")


class Urlhaus(Check):
    meta = CheckMeta(
        id="urlhaus",
        name="URLhaus malware blacklist",
        description="Checks abuse.ch URLhaus, a community blacklist of hosts distributing malware.",
        category=Category.REPUTATION,
        kind=Kind.DETERMINISTIC,
        weight=1.0,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        key = ctx.settings.urlhaus_auth_key
        if not key:
            return self.skipped("URLhaus Auth-Key not configured.")
        try:
            r = await ctx.http.post(API_URL, data={"host": ctx.domain}, headers={"Auth-Key": key})
        except httpx.HTTPError as exc:
            return self.errored(f"URLhaus unreachable ({type(exc).__name__}).")
        if r.status_code != 200:
            return self.errored(f"URLhaus lookup failed (HTTP {r.status_code}).")
        try:
            body = r.json()
        except ValueError:
            return self.errored("URLhaus returned an unreadable answer.")

        status = body.get("query_status")
        ref = (
            body.get("urlhaus_reference")
            or f"https://urlhaus.abuse.ch/browse.php?search={ctx.domain}"
        )
        if status == "no_results":
            return self.passed(
                100,
                "Not listed on URLhaus.",
                details=["No malware distribution has been reported for this host."],
                evidence=[Evidence(label="URLhaus", value="not listed")],
                data={"listed": False},
            )
        if status != "ok":
            return self.errored(f"URLhaus could not check this host ({status}).")

        urls = body.get("urls") or []
        online = [u for u in urls if u.get("url_status") == "online"]
        blacklists = body.get("blacklists") or {}
        bad_lists = {
            k: v
            for k, v in blacklists.items()
            if isinstance(v, str)
            and v != "not listed"
            and any(b in v for b in BAD_BLOCKLIST_VALUES)
        }
        data = {
            "listed": True,
            "urls_count": len(urls),
            "online_count": len(online),
            "first_seen": body.get("firstseen"),
            "blacklists": blacklists,
        }
        evidence = [
            Evidence(label="Malware URLs reported", value=str(len(urls)), url=ref),
            Evidence(label="Still online", value=str(len(online))),
        ]
        if body.get("firstseen"):
            evidence.append(Evidence(label="First seen", value=str(body["firstseen"])))
        for k, v in bad_lists.items():
            evidence.append(Evidence(label=k.replace("_", " ").upper(), value=v))

        if online or bad_lists:
            return self.result(
                Status.FAIL,
                0,
                "Listed on URLhaus for distributing malware.",
                details=[
                    "This host currently serves malware or is on a domain blocklist. "
                    "Do not download anything or enter payment data."
                ],
                evidence=evidence,
                data=data,
                cap=LISTED_CAP,
            )
        # Team decision: any URLhaus history is critical, even if now offline.
        return self.result(
            Status.FAIL,
            0,
            "Previously reported on URLhaus for distributing malware (now offline).",
            details=[
                "Malware was hosted on this domain in the past, so the site has been "
                "compromised at least once. Do not enter payment data."
            ],
            evidence=evidence,
            data=data,
            cap=LISTED_CAP,
        )
