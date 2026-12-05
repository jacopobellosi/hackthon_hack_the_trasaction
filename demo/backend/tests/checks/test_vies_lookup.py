import httpx
import pytest

from app.checks import vies_lookup
from app.checks.vies_lookup import ViesLookup
from app.core.models import CheckResult, Status

CHECK = ViesLookup()
URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/IT/vat/00488410010"


def vies_body(valid=True, name="ROSSI MODA S.R.L.", user_error="VALID"):
    return {
        "isValid": valid,
        "requestDate": "2026-12-05T10:00:00.000Z",
        "userError": user_error,
        "name": name if valid else "---",
        "address": "VIA ROMA 1 \n20100 MILANO MI\n" if valid else "---",
        "vatNumber": "00488410010",
    }


def ctx_with_piva(make_ctx, hint=None, piva="00488410010"):
    ctx = make_ctx("shop.example.it")
    ctx.results["piva_presence"] = CheckResult(
        id="piva_presence",
        status=Status.PASS,
        score=100,
        summary="",
        data={"piva": piva, "country": "IT", "company_name_hint": hint},
    )
    return ctx


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def _sleep(_):
        return None

    monkeypatch.setattr(vies_lookup.asyncio, "sleep", _sleep)


async def test_valid_vat(make_ctx, respx_mock):
    respx_mock.get(URL).respond(200, json=vies_body())
    r = await CHECK.run(ctx_with_piva(make_ctx, hint="Rossi Moda S.r.l."))
    assert r.status == Status.PASS and r.score == 100
    assert r.data["valid"] is True
    assert r.data["name"] == "ROSSI MODA S.R.L."
    assert r.data["address"] == "VIA ROMA 1, 20100 MILANO MI"
    assert r.cap is None


async def test_invalid_vat_caps(make_ctx, respx_mock):
    respx_mock.get(URL).respond(200, json=vies_body(valid=False, user_error="INVALID"))
    r = await CHECK.run(ctx_with_piva(make_ctx))
    assert r.status == Status.FAIL and r.cap == 30
    assert r.data["valid"] is False and r.data["name"] == "" and r.data["address"] == ""


async def test_member_state_unavailable_is_error(make_ctx, respx_mock):
    respx_mock.get(URL).respond(200, json=vies_body(valid=False, user_error="MS_UNAVAILABLE"))
    r = await CHECK.run(ctx_with_piva(make_ctx))
    assert r.status == Status.ERROR and r.score is None and r.cap is None


async def test_http_5xx_retried_then_error(make_ctx, respx_mock):
    route = respx_mock.get(URL).respond(503)
    r = await CHECK.run(ctx_with_piva(make_ctx))
    assert r.status == Status.ERROR
    assert route.call_count == 2


async def test_concurrency_error_retried(make_ctx, respx_mock):
    route = respx_mock.get(URL)
    route.side_effect = [
        httpx.Response(200, json=vies_body(valid=False, user_error="MS_MAX_CONCURRENT_REQ")),
        httpx.Response(200, json=vies_body()),
    ]
    r = await CHECK.run(ctx_with_piva(make_ctx))
    assert r.status == Status.PASS


async def test_network_error(make_ctx, respx_mock):
    respx_mock.get(URL).mock(side_effect=httpx.ConnectTimeout("t"))
    r = await CHECK.run(ctx_with_piva(make_ctx))
    assert r.status == Status.ERROR


async def test_name_mismatch_warns(make_ctx, respx_mock):
    respx_mock.get(URL).respond(200, json=vies_body(name="IDRAULICA BRAMBILLA SNC"))
    r = await CHECK.run(ctx_with_piva(make_ctx, hint="Fashion Outlet Srl"))
    assert r.status == Status.WARN
    assert r.data["valid"] is True


async def test_no_piva_skipped(make_ctx):
    ctx = make_ctx("shop.example.it")
    assert (await CHECK.run(ctx)).status == Status.SKIPPED
    ctx = ctx_with_piva(make_ctx, piva=None)
    r = await CHECK.run(ctx)
    assert r.status == Status.SKIPPED and "not_applicable" not in r.data


async def test_not_applicable_propagates(make_ctx):
    ctx = make_ctx("shop.example.com")
    ctx.results["piva_presence"] = CheckResult(
        id="piva_presence",
        status=Status.SKIPPED,
        summary="",
        data={"piva": None, "not_applicable": True},
    )
    r = await CHECK.run(ctx)
    assert r.status == Status.SKIPPED and r.data["not_applicable"] is True
