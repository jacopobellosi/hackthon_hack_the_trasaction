import json

import httpx
import pytest

from app.checks.payee_verification import PayeeVerification
from app.config import Settings
from app.core.models import CheckResult, Status
from app.services.payee import (
    MockPayeeVerifier,
    ObpPayeeVerifier,
    classify_match,
    extract_holder,
    get_payee_verifier,
    load_mock_table,
    normalize_name,
)

CHECK = PayeeVerification()
# synthetic IBANs from app/data/mock_ibans.json (fictional ABI 99999)
IBAN_UNIEURO = "IT17T9999901600000000123456"
IBAN_PRIVATE = "IT85Z9999901600000000654321"
IBAN_CLOSE = "IT78N9999901600000000999000"
IBAN_LT = "LT089999900000135790"
IBAN_UNKNOWN = "IT21X0306909606000000123456"
OBP = "https://obp.example.test"
OBP_SETTINGS = Settings(
    _env_file=None,
    obp_base_url=OBP,
    obp_username="demo",
    obp_password="demo-pw",
    obp_consumer_key="ck",
)


def ctx_for(make_ctx, iban, vies_name="UNIEURO S.P.A.", settings=None, hint=None):
    ctx = make_ctx("unieuro.it", iban=iban, settings=settings)
    ctx.results["piva_presence"] = CheckResult(
        id="piva_presence",
        status=Status.PASS,
        summary="",
        data={"piva": "00876320409", "country": "IT", "company_name_hint": hint},
    )
    ctx.results["vies_lookup"] = CheckResult(
        id="vies_lookup",
        status=Status.PASS,
        summary="",
        data={"valid": vies_name is not None, "name": vies_name, "country": "IT"},
    )
    return ctx


@pytest.mark.parametrize(
    ("expected", "actual", "outcome"),
    [
        ("UNIEURO S.P.A.", "Unieuro SpA", "match"),
        ("ROSSI MODA S.R.L. A SOCIO UNICO", "Rossi Moda srl", "match"),
        ("ROSSI MARIO", "Mario Rossi", "match"),
        ("Rossi Moda Srl", "Rossi Mode Srl", "close_match"),
        ("MEDIAMARKET S.P.A.", "MEDIAMARKET RETAIL SRL", "close_match"),
        ("UNIEURO S.P.A.", "ESPOSITO GIUSEPPE", "no_match"),
    ],
)
def test_classify_match(expected, actual, outcome):
    assert classify_match(expected, actual)[0] == outcome


def test_normalize_name():
    assert normalize_name("Società Rossi & Figli S.r.l.s.") == "rossi e figli"


def test_mock_table_is_valid_and_synthetic():
    from schwifty import IBAN

    table = load_mock_table()
    assert len(table) >= 4
    for iban in table:
        IBAN(iban)  # checksum-valid


def test_get_payee_verifier_picks_adapter(http):
    assert isinstance(get_payee_verifier(Settings(_env_file=None), http), MockPayeeVerifier)
    assert isinstance(get_payee_verifier(OBP_SETTINGS, http), ObpPayeeVerifier)


def test_extract_holder_precedence():
    acc = {"label": "Rossi Moda Srl", "owners": [{"display_name": "demo_user"}]}
    assert extract_holder(acc) == "Rossi Moda Srl"
    acc["account_attributes"] = [{"name": "HOLDER_NAME", "value": "Rossi Moda S.r.l."}]
    assert extract_holder(acc) == "Rossi Moda S.r.l."
    assert extract_holder({"owners": [{"display_name": "Mario"}]}) == "Mario"


async def test_no_iban_skipped(make_ctx):
    r = await CHECK.run(make_ctx("unieuro.it"))
    assert r.status == Status.SKIPPED and r.summary == "No IBAN provided."
    assert r.data["not_applicable"] is True


async def test_invalid_iban_fails(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, "IT17T9999901600000000123457"))
    assert r.status == Status.FAIL and r.cap is None
    assert r.data["iban_valid"] is False


async def test_mock_match_passes(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, IBAN_UNIEURO))
    assert r.status == Status.PASS and r.score == 100
    assert r.data["match"] == "match" and r.data["source"] == "mock"
    labels = {e.label: e.value for e in r.evidence}
    assert labels["Expected holder (VIES registry)"] == "UNIEURO S.P.A."
    assert labels["Actual account holder"] == "UNIEURO S.P.A."
    assert labels["Verification source"].startswith("Local mock")


async def test_mock_no_match_caps(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, IBAN_PRIVATE))
    assert r.status == Status.FAIL and r.cap == 25
    assert r.data["holder_name"] == "ESPOSITO GIUSEPPE"
    assert r.data["expected_name"] == "UNIEURO S.P.A."


async def test_close_match_warns(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, IBAN_CLOSE, vies_name="MEDIAMARKET S.P.A."))
    assert r.status == Status.WARN and r.cap is None
    assert r.data["match"] == "close_match"


async def test_foreign_iban_flagged(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, IBAN_LT))
    assert r.data["foreign_iban"] is True
    assert r.status == Status.FAIL and r.cap == 25


async def test_unknown_iban_not_found(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, IBAN_UNKNOWN))
    assert r.status == Status.WARN and r.data["match"] == "not_found"


async def test_falls_back_to_site_name_hint(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, IBAN_UNIEURO, vies_name=None, hint="Unieuro S.p.A."))
    assert r.status == Status.PASS
    assert r.data["expected_name_source"] == "name shown on the website"


async def test_no_expected_name_skipped(make_ctx):
    r = await CHECK.run(ctx_for(make_ctx, IBAN_UNIEURO, vies_name=None))
    assert r.status == Status.SKIPPED and "not_applicable" not in r.data


async def test_obp_match(make_ctx, respx_mock):
    login = respx_mock.post(f"{OBP}/my/logins/direct").respond(201, json={"token": "tok"})
    query = respx_mock.post(f"{OBP}/obp/v4.0.0/management/accounts/account-routing-query").respond(
        200, json={"id": "acc-1", "label": "Unieuro S.p.A.", "owners": []}
    )
    r = await CHECK.run(ctx_for(make_ctx, IBAN_UNKNOWN, settings=OBP_SETTINGS))
    assert r.status == Status.PASS and r.data["source"] == "obp"
    assert 'username="demo"' in login.calls.last.request.headers["DirectLogin"]
    req = query.calls.last.request
    assert req.headers["DirectLogin"] == 'token="tok"'
    assert json.loads(req.content) == {
        "account_routing": {"scheme": "IBAN", "address": IBAN_UNKNOWN}
    }


async def test_obp_error_falls_back_to_mock(make_ctx, respx_mock):
    respx_mock.post(f"{OBP}/my/logins/direct").mock(side_effect=httpx.ConnectError("down"))
    r = await CHECK.run(ctx_for(make_ctx, IBAN_PRIVATE, settings=OBP_SETTINGS))
    assert r.data["source"] == "mock"
    assert r.status == Status.FAIL and r.cap == 25
    assert any("Open Bank Project sandbox unavailable" in d for d in r.details)


async def test_obp_unknown_account_falls_back_to_mock(make_ctx, respx_mock):
    respx_mock.post(f"{OBP}/my/logins/direct").respond(201, json={"token": "tok"})
    respx_mock.post(f"{OBP}/obp/v4.0.0/management/accounts/account-routing-query").respond(
        404, json={"code": 404, "message": "OBP-30073: Bank Account not found"}
    )
    r = await CHECK.run(ctx_for(make_ctx, IBAN_UNIEURO, settings=OBP_SETTINGS))
    assert r.data["source"] == "mock" and r.status == Status.PASS
