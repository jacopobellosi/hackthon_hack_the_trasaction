"""vies_lookup: cross-check the VAT number on the EU VIES registry."""

from __future__ import annotations

import asyncio
import re

import httpx

from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind, Status
from app.services.payee import name_similarity

VIES_URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{number}"
VIES_PUBLIC_PAGE = "https://ec.europa.eu/taxation_customs/vies/#/vat-validation"
# userError values meaning "VIES could not answer", not "number invalid"
UNAVAILABLE = {
    "MS_UNAVAILABLE",
    "SERVICE_UNAVAILABLE",
    "TIMEOUT",
    "MS_MAX_CONCURRENT_REQ",
    "GLOBAL_MAX_CONCURRENT_REQ",
    "VAT_BLOCKED",
    "IP_BLOCKED",
    "SYSTEM_ERROR",
}
RETRYABLE = {"MS_MAX_CONCURRENT_REQ", "GLOBAL_MAX_CONCURRENT_REQ", "SERVICE_UNAVAILABLE"}
NAME_MISMATCH_THRESHOLD = 60  # token_set_ratio below this = different company
INVALID_CAP = 30


def _clean(value: object) -> str | None:
    """VIES uses '---' for undisclosed fields."""
    if not isinstance(value, str):
        return None
    v = " ".join(value.replace("\n", ", ").split()).replace(" ,", ",").strip(" ,")
    v = re.sub(r"\s*!!.*$", "", v)  # VIES artefact: "PITTARELLO S.P.A. !!S.P.A."
    return None if not v or set(v) <= {"-"} else v


class ViesLookup(Check):
    meta = CheckMeta(
        id="vies_lookup",
        name="VAT number on EU registry (VIES)",
        description="Checks on the European Commission's VIES registry that the VAT number "
        "exists, is active and which company it belongs to.",
        category=Category.IDENTITY,
        kind=Kind.DETERMINISTIC,
        weight=2.0,
        depends_on=["piva_presence"],
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        dep = ctx.dep("piva_presence")
        number = dep.data.get("piva") if dep else None
        if not number:
            if dep and dep.data.get("not_applicable"):
                return self.not_applicable("Not an Italian merchant: no VAT number to look up.")
            return self.skipped("No valid VAT number found on the site to look up.")
        country = (dep.data.get("country") or "IT") if dep else "IT"
        country = "EL" if country == "GR" else country
        url = VIES_URL.format(cc=country, number=number)

        body: dict = {}
        for attempt in range(2):
            try:
                r = await ctx.http.get(url, headers={"Accept": "application/json"})
            except httpx.HTTPError as exc:
                return self.errored(f"VIES registry unreachable ({type(exc).__name__}).")
            if r.status_code >= 500 or r.status_code == 429:
                if attempt == 0:
                    await asyncio.sleep(1.0)
                    continue
                return self.errored(f"VIES registry unavailable (HTTP {r.status_code}).")
            try:
                body = r.json()
            except ValueError:
                return self.errored("VIES registry returned an unreadable answer.")
            err = str(body.get("userError") or "")
            if err in RETRYABLE and attempt == 0:
                await asyncio.sleep(1.0)
                continue
            break

        err = str(body.get("userError") or "")
        if err in UNAVAILABLE or (r.status_code >= 400 and "isValid" not in body):
            return self.errored(
                f"VIES could not verify the number right now ({err or f'HTTP {r.status_code}'}).",
                details=[
                    "The national registry behind VIES is temporarily unavailable; try again later."
                ],
            )

        vat = f"{country}{number}"
        valid = bool(body.get("isValid"))
        name = _clean(body.get("name"))
        address = _clean(body.get("address"))
        data = {
            "valid": valid,
            "name": name or "",  # contract: str, may be empty
            "address": address or "",
            "country": country,
            "vat_number": number,
            "request_date": body.get("requestDate"),
        }
        evidence = [Evidence(label="VAT number", value=vat, url=VIES_PUBLIC_PAGE)]

        if not valid:
            return self.result(
                Status.FAIL,
                0,
                f"VAT number {vat} is not active on the EU VIES registry.",
                details=[
                    "The number does not exist or is not enabled for intra-EU operations.",
                    "A shop showing a non-registered VAT number may be fake or using someone "
                    "else's identity.",
                ],
                evidence=[*evidence, Evidence(label="VIES result", value="INVALID")],
                data=data,
                cap=INVALID_CAP,
            )

        evidence.append(Evidence(label="VIES result", value="VALID"))
        if name:
            evidence.append(Evidence(label="Registered name", value=name))
        if address:
            evidence.append(Evidence(label="Registered address", value=address))

        hint = dep.data.get("company_name_hint") if dep else None
        if name and hint:
            _, set_ratio = name_similarity(name, hint)
            data["name_similarity"] = set_ratio
            if set_ratio < NAME_MISMATCH_THRESHOLD:
                evidence.append(Evidence(label="Name shown on site", value=hint))
                return self.warned(
                    40,
                    f'VAT number is registered to "{name}", not to "{hint}" shown on the site.',
                    details=[
                        "The VAT number exists but belongs to a company with a different name.",
                        "Fake shops often copy the P.IVA of a real company to look legitimate.",
                    ],
                    evidence=evidence,
                    data=data,
                )

        if not name:
            return self.passed(
                85,
                f"VAT number {vat} is active on VIES (name not disclosed).",
                details=[
                    "The registry confirms the number but this country does not publish "
                    "the company name."
                ],
                evidence=evidence,
                data=data,
            )
        return self.passed(
            100,
            f"VAT number is active and registered to {name.rstrip('.')}.",
            details=["The EU VIES registry confirms the company behind the shop exists."],
            evidence=evidence,
            data=data,
        )
