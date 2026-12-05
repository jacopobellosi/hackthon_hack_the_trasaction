from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.checks import domain_age
from app.checks.domain_age import DomainAge, parse_whois, score_for
from app.core.models import Status

CHECK = DomainAge()
BOOTSTRAP = {
    "services": [
        [["com", "net"], ["https://rdap.verisign.com/com/v1/"]],
        [["shop"], ["https://rdap.gmoregistry.net/rdap/"]],
    ]
}
NIC_IT_WHOIS = """
Domain:             negozio-esempio.it
Status:             ok
Created:            2009-12-11 15:41:21
Last Update:        2026-10-04 00:46:31

Registrant
  Organization:     Rossi Moda Srl
  Created:          2026-09-30 15:06:05

Registrar
  Organization:     Register S.p.a.
  Name:             REGISTER-REG
"""


def iso(days_ago: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture(autouse=True)
def reset_bootstrap():
    domain_age._bootstrap_cache.clear()
    yield
    domain_age._bootstrap_cache.clear()


@pytest.fixture
def bootstrap(respx_mock):
    respx_mock.get(domain_age.IANA_BOOTSTRAP).respond(200, json=BOOTSTRAP)
    return respx_mock


def rdap(days_ago: int) -> dict:
    return {
        "events": [
            {"eventAction": "registration", "eventDate": iso(days_ago)},
            {"eventAction": "expiration", "eventDate": iso(-365)},
        ],
        "entities": [
            {"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", "Example Reg"]]]}
        ],
    }


@pytest.mark.parametrize(
    ("days", "status", "score"),
    [(5, "fail", 5), (100, "warn", 30), (300, "warn", 60), (500, "pass", 80), (4000, "pass", 100)],
)
def test_score_bands(days, status, score):
    assert score_for(days) == (status, score)


def test_parse_whois_takes_domain_created_not_registrant():
    info = parse_whois(NIC_IT_WHOIS)
    assert info["created"].date().isoformat() == "2009-12-11"
    assert info["registrar"] == "Register S.p.a."
    assert info["registrant"] == "Rossi Moda Srl"


async def test_old_domain_via_rdap(make_ctx, bootstrap):
    bootstrap.get("https://rdap.verisign.com/com/v1/domain/example-shop.com").respond(
        200, json=rdap(4000)
    )
    r = await CHECK.run(make_ctx("www.example-shop.com"))
    assert r.status == Status.PASS and r.score == 100
    assert r.data["source"] == "rdap"
    assert r.data["registrar"] == "Example Reg"
    assert r.data["age_days"] == 4000


async def test_brand_new_domain_fails(make_ctx, bootstrap):
    bootstrap.get("https://rdap.gmoregistry.net/rdap/domain/amazon-offerte.shop").respond(
        200, json=rdap(12)
    )
    r = await CHECK.run(make_ctx("amazon-offerte.shop"))
    assert r.status == Status.FAIL and r.score == 5
    assert r.cap is None


async def test_registrable_domain_used_for_subdomains(make_ctx, bootstrap):
    route = bootstrap.get("https://rdap.verisign.com/com/v1/domain/example-shop.com").respond(
        200, json=rdap(100)
    )
    r = await CHECK.run(make_ctx("store.eu.example-shop.com"))
    assert route.called
    assert r.status == Status.WARN and r.score == 30


async def test_it_domain_uses_nic_whois(make_ctx, bootstrap, monkeypatch):
    calls = []

    async def fake_whois(server, query, timeout=8.0):
        calls.append((server, query))
        return NIC_IT_WHOIS

    monkeypatch.setattr(domain_age, "whois_query", fake_whois)
    r = await CHECK.run(make_ctx("negozio-esempio.it"))
    assert calls == [("whois.nic.it", "negozio-esempio.it")]
    assert r.status == Status.PASS
    assert r.data["source"] == "whois"
    assert r.data["registrant"] == "Rossi Moda Srl"


async def test_falls_back_to_crtsh(make_ctx, bootstrap, monkeypatch):
    async def broken_whois(server, query, timeout=8.0):
        raise OSError("refused")

    monkeypatch.setattr(domain_age, "whois_query", broken_whois)
    bootstrap.get(domain_age.CRTSH_URL).respond(
        200,
        json=[
            {"not_before": iso(20)[:-1], "name_value": "negozio-esempio.it"},
            {"not_before": iso(40)[:-1], "name_value": "www.negozio-esempio.it"},
        ],
    )
    r = await CHECK.run(make_ctx("negozio-esempio.it"))
    assert r.data["source"] == "crt.sh"
    assert r.data["age_days"] == 40
    assert r.status == Status.WARN  # 40 days -> < 6 months
    assert any("lower bound" in d for d in r.details)


async def test_all_sources_fail_is_error(make_ctx, respx_mock):
    respx_mock.get(domain_age.IANA_BOOTSTRAP).mock(side_effect=httpx.ConnectError("x"))
    respx_mock.get(domain_age.CRTSH_URL).respond(502)
    r = await CHECK.run(make_ctx("example-shop.com"))
    assert r.status == Status.ERROR and r.score is None
