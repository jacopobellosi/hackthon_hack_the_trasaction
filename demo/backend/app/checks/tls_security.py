"""tls_security: HTTPS, HTTP->HTTPS redirect, certificate and security headers."""

from __future__ import annotations

import asyncio
import ssl
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse

import httpx

from app.core.check import Check
from app.core.context import USER_AGENT, ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind

EXPIRY_WARN_DAYS = 14


def _rdn(name: tuple, key: str) -> str | None:
    for rdn in name or ():
        for k, v in rdn:
            if k == key:
                return v
    return None


async def fetch_certificate(host: str, timeout: float = 8.0) -> dict:
    """Peer certificate summary (monkeypatched in tests).

    {"valid": bool, "error": str|None, "issuer": str|None, "subject_org": str|None,
     "not_after": datetime|None}
    """
    try:  # same trust store as httpx
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:  # pragma: no cover
        ctx = ssl.create_default_context()
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(host, 443, ssl=ctx, server_hostname=host), timeout
        )
    except ssl.SSLCertVerificationError as exc:
        return {
            "valid": False,
            "error": exc.verify_message or str(exc),
            "issuer": None,
            "subject_org": None,
            "not_after": None,
        }
    try:
        cert = writer.get_extra_info("peercert") or {}
    finally:
        writer.close()
    not_after = cert.get("notAfter")
    return {
        "valid": True,
        "error": None,
        "issuer": _rdn(cert.get("issuer"), "organizationName")
        or _rdn(cert.get("issuer"), "commonName"),
        "subject_org": _rdn(cert.get("subject"), "organizationName"),
        "not_after": (
            datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), UTC) if not_after else None
        ),
    }


async def http_redirects_to_https(http: httpx.AsyncClient, host: str) -> bool | None:
    """True/False if plain HTTP redirects to HTTPS; None if HTTP is not served at all."""
    url = f"http://{host}/"
    for _ in range(6):
        try:
            r = await http.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=False)
        except httpx.HTTPError:
            return None
        if r.status_code in (301, 302, 303, 307, 308) and "location" in r.headers:
            url = urljoin(url, r.headers["location"])
            if url.startswith("https://"):
                return True
            continue
        return False
    return False


class TlsSecurity(Check):
    meta = CheckMeta(
        id="tls_security",
        name="HTTPS & security headers",
        description="Checks that the site is served over HTTPS with a valid certificate, "
        "redirects plain HTTP and sends basic security headers.",
        category=Category.DOMAIN,
        kind=Kind.DETERMINISTIC,
        weight=0.75,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        host = urlparse(ctx.url).hostname or ctx.domain
        page_task = ctx.fetch(f"https://{host}/")
        cert_task = fetch_certificate(host, ctx.settings.http_timeout_s)
        redirect_task = http_redirects_to_https(ctx.http, host)
        page, cert, redirect = await asyncio.gather(
            page_task, cert_task, redirect_task, return_exceptions=True
        )
        if isinstance(page, BaseException):
            page = None
        if isinstance(cert, BaseException):
            cert = None
        if isinstance(redirect, BaseException):
            redirect = None

        evidence: list[Evidence] = []
        data: dict = {"https": page is not None, "http_redirect": redirect}
        if cert and not cert["valid"]:
            data.update(cert_valid=False, cert_error=cert["error"])
            return self.failed(
                0,
                "The site's security certificate is not valid.",
                details=[
                    f"Certificate error: {cert['error']}.",
                    "Your connection may not be private: never enter card details on such a site.",
                ],
                evidence=[Evidence(label="Certificate", value=f"invalid ({cert['error']})")],
                data=data,
            )
        if page is None:
            return self.failed(
                0,
                "The site is not reachable over HTTPS.",
                details=[
                    "Without HTTPS, data you type (addresses, card numbers) travels unencrypted."
                ],
                evidence=[Evidence(label="HTTPS", value="not available")],
                data=data,
            )

        score = 100
        details: list[str] = []
        headers = {k.lower(): v for k, v in page.headers.items()}
        evidence.append(Evidence(label="HTTPS", value="yes"))

        if urlparse(page.url).scheme != "https":
            score -= 30
            details.append("The HTTPS address redirects back to plain HTTP.")
        if redirect is False:
            score -= 20
            details.append("Plain HTTP is served without redirecting to HTTPS.")
        evidence.append(
            Evidence(
                label="HTTP → HTTPS redirect",
                value={True: "yes", False: "no", None: "HTTP not served"}[redirect],
            )
        )

        if cert:
            data.update(cert_valid=True, cert_issuer=cert["issuer"], cert_org=cert["subject_org"])
            if cert["issuer"]:
                evidence.append(Evidence(label="Certificate issuer", value=cert["issuer"]))
            if cert["subject_org"]:
                evidence.append(
                    Evidence(label="Certificate organisation", value=cert["subject_org"])
                )
                details.append(
                    f"The certificate is issued to an identified organisation "
                    f"({cert['subject_org']})."
                )
            if cert["not_after"]:
                days_left = (cert["not_after"] - datetime.now(UTC)).days
                data["cert_days_left"] = days_left
                evidence.append(
                    Evidence(
                        label="Certificate expires",
                        value=f"{cert['not_after'].date().isoformat()} ({days_left} days)",
                    )
                )
                if days_left < EXPIRY_WARN_DAYS:
                    score -= 10
                    details.append("The certificate expires very soon.")

        hsts = headers.get("strict-transport-security")
        csp = headers.get("content-security-policy", "")
        present = {
            "Strict-Transport-Security": bool(hsts),
            "Content-Security-Policy": bool(csp),
            "X-Content-Type-Options": headers.get("x-content-type-options", "").lower()
            == "nosniff",
            "Clickjacking protection": bool(headers.get("x-frame-options"))
            or "frame-ancestors" in csp,
        }
        penalties = {
            "Strict-Transport-Security": 15,
            "Content-Security-Policy": 5,
            "X-Content-Type-Options": 5,
            "Clickjacking protection": 5,
        }
        missing = [h for h, ok in present.items() if not ok]
        for h in missing:
            score -= penalties[h]
        data["security_headers"] = present
        evidence.append(
            Evidence(
                label="Security headers",
                value=f"{len(present) - len(missing)}/{len(present)} present",
            )
        )
        if missing:
            details.append("Missing security headers: " + ", ".join(missing) + ".")

        score = max(40, score)
        if score >= 80:
            return self.passed(
                score,
                "Secure HTTPS connection with a valid certificate.",
                details=details or ["HTTPS, redirect and security headers are in place."],
                evidence=evidence,
                data=data,
            )
        return self.warned(
            score,
            "HTTPS works, but some basic protections are missing.",
            details=[
                *details,
                "These are hygiene signals: well-run shops usually "
                "configure them, scam kits often do not.",
            ],
            evidence=evidence,
            data=data,
        )
