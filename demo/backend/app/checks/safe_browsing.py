"""safe_browsing: Google Safe Browsing v4 blacklist lookup."""

from __future__ import annotations

import httpx

from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind, Status

API_URL = "https://safebrowsing.googleapis.com/v4/threatMatches:find"
TRANSPARENCY_URL = "https://transparencyreport.google.com/safe-browsing/search?url={domain}"
LISTED_CAP = 10
THREAT_LABELS = {
    "MALWARE": "malware",
    "SOCIAL_ENGINEERING": "phishing / deceptive site",
    "UNWANTED_SOFTWARE": "unwanted software",
    "POTENTIALLY_HARMFUL_APPLICATION": "harmful application",
}


class SafeBrowsing(Check):
    meta = CheckMeta(
        id="safe_browsing",
        name="Google Safe Browsing",
        description="Checks whether Google has flagged the site for phishing, scams or malware.",
        category=Category.REPUTATION,
        kind=Kind.DETERMINISTIC,
        weight=1.5,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        key = ctx.settings.google_safe_browsing_key
        if not key:
            return self.skipped("Google Safe Browsing key not configured.")
        urls = list(
            dict.fromkeys(
                [
                    ctx.url,
                    f"https://{ctx.domain}/",
                    f"http://{ctx.domain}/",
                    f"https://www.{ctx.domain}/",
                ]
            )
        )
        body = {
            "client": {"clientId": "kym-scanner", "clientVersion": "0.1"},
            "threatInfo": {
                "threatTypes": list(THREAT_LABELS),
                "platformTypes": ["ANY_PLATFORM"],
                "threatEntryTypes": ["URL"],
                "threatEntries": [{"url": u} for u in urls],
            },
        }
        try:
            r = await ctx.http.post(API_URL, params={"key": key}, json=body)
        except httpx.HTTPError as exc:
            return self.errored(f"Safe Browsing unreachable ({type(exc).__name__}).")
        if r.status_code != 200:
            return self.errored(f"Safe Browsing lookup failed (HTTP {r.status_code}).")
        try:
            matches = r.json().get("matches") or []
        except ValueError:
            return self.errored("Safe Browsing returned an unreadable answer.")

        report = TRANSPARENCY_URL.format(domain=ctx.domain)
        if not matches:
            return self.passed(
                100,
                "Not on Google's list of dangerous sites.",
                details=[
                    "Google Safe Browsing has no phishing or malware reports for this site. "
                    "New scam shops may not be listed yet."
                ],
                evidence=[Evidence(label="Safe Browsing", value="not listed", url=report)],
                data={"listed": False, "threats": []},
            )
        threats = sorted({m.get("threatType", "UNKNOWN") for m in matches})
        labels = [THREAT_LABELS.get(t, t.lower()) for t in threats]
        return self.result(
            Status.FAIL,
            0,
            f"Flagged by Google Safe Browsing as {', '.join(labels)}.",
            details=[
                "Google has identified this site as dangerous. Do not buy or enter any "
                "personal or payment data."
            ],
            evidence=[Evidence(label="Threat", value=lbl, url=report) for lbl in labels],
            data={
                "listed": True,
                "threats": threats,
                "matched_urls": sorted({m.get("threat", {}).get("url", "") for m in matches}),
            },
            cap=LISTED_CAP,
        )
