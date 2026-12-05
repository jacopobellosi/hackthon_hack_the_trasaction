"""payee_verification: does the IBAN the shop asks you to pay belong to the shop?"""

from __future__ import annotations

from schwifty import IBAN
from schwifty.exceptions import SchwiftyException

from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind, Status
from app.services.payee import get_payee_verifier

NAME_MISMATCH_CAP = 25
SOURCE_LABEL = {"obp": "Open Bank Project sandbox", "mock": "Local mock bank (demo data)"}


class PayeeVerification(Check):
    meta = CheckMeta(
        id="payee_verification",
        name="IBAN holder matches the merchant",
        description="Verification of Payee: checks that the bank account you are asked to pay "
        "is held by the company registered behind the shop (mandatory in the EU since "
        "October 2025).",
        category=Category.PAYMENTS,
        kind=Kind.DETERMINISTIC,
        weight=2.0,
        depends_on=["vies_lookup"],
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        if not ctx.iban:
            return self.not_applicable("No IBAN provided.")
        try:
            iban = IBAN(ctx.iban)
        except (SchwiftyException, ValueError) as exc:
            return self.failed(
                10,
                "The IBAN provided is not valid.",
                details=[
                    f"{exc}.",
                    "Double-check the IBAN: a wrong IBAN sends money to nobody, or "
                    "to someone else.",
                ],
                evidence=[Evidence(label="IBAN", value=ctx.iban)],
                data={"iban_valid": False},
            )

        vies = ctx.dep("vies_lookup")
        piva = ctx.dep("piva_presence")
        expected = vies.data.get("name") if vies and vies.data.get("valid") else None
        expected_source = "VIES registry"
        if not expected and piva and piva.data.get("company_name_hint"):
            expected, expected_source = piva.data["company_name_hint"], "name shown on the website"
        merchant_country = (vies.data.get("country") if vies else None) or (
            piva.data.get("country") if piva else None
        )

        evidence = [Evidence(label="IBAN", value=iban.formatted)]
        if iban.bank_name:
            evidence.append(Evidence(label="Bank", value=iban.bank_name))
        if not expected:
            return self.skipped(
                "Merchant legal name unknown: cannot compare it with the IBAN holder.",
                details=["Verification of Payee needs the company name from the VAT registry."],
                evidence=evidence,
                data={"iban_valid": True, "iban_country": iban.country_code},
            )

        verifier = get_payee_verifier(ctx.settings, ctx.http)
        res = await verifier.verify(iban.compact, expected)
        evidence += [
            Evidence(label=f"Expected holder ({expected_source})", value=expected),
            Evidence(label="Actual account holder", value=res.holder_name or "unknown"),
            Evidence(label="Verification source", value=SOURCE_LABEL[res.source]),
        ]
        if res.similarity is not None:
            evidence.append(Evidence(label="Name similarity", value=f"{res.similarity}%"))
        details = list(res.notes)
        merchant_country = {"EL": "GR"}.get(merchant_country or "", merchant_country)
        foreign = bool(merchant_country and merchant_country != iban.country_code)
        if foreign:
            details.append(
                f"The IBAN is from {iban.country_code} while the merchant is registered in "
                f"{merchant_country}: scam shops often use foreign online accounts."
            )
        data = {
            "iban_valid": True,
            "iban_country": iban.country_code,
            "match": res.match,
            "expected_name": expected,
            "expected_name_source": expected_source,
            "holder_name": res.holder_name,
            "similarity": res.similarity,
            "source": res.source,
            "foreign_iban": foreign,
        }

        if res.match == "match":
            return self.passed(
                85 if foreign else 100,
                f'IBAN holder "{res.holder_name}" matches the merchant.',
                details=["The account belongs to the company behind the shop.", *details],
                evidence=evidence,
                data=data,
            )
        if res.match == "close_match":
            return self.warned(
                60,
                f'IBAN holder "{res.holder_name}" is similar, not identical, to "{expected}".',
                details=[
                    "Banks report this as a 'close match': check the name carefully before paying.",
                    *details,
                ],
                evidence=evidence,
                data=data,
            )
        if res.match == "no_match":
            return self.result(
                Status.FAIL,
                0,
                f'IBAN belongs to "{res.holder_name}", not to the merchant "{expected}".',
                details=[
                    "The money would go to someone other than the shop. This is the typical "
                    "pattern of fake shops and invoice-redirection fraud: do not pay.",
                    *details,
                ],
                evidence=evidence,
                data=data,
                cap=NAME_MISMATCH_CAP,
            )
        return self.warned(
            40,
            "The account holder could not be verified.",
            details=[
                "The bank could not confirm who owns this IBAN. Prefer a buyer-protected "
                "payment method.",
                *details,
            ],
            evidence=evidence,
            data=data,
        )
