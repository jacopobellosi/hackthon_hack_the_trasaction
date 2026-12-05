from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.checks import tls_security
from app.checks.tls_security import TlsSecurity
from app.core.models import Status

CHECK = TlsSecurity()
GOOD_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000",
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
}


def cert(valid=True, days_left=90, org=None, error=None):
    return {
        "valid": valid,
        "error": error,
        "issuer": "Let's Encrypt" if valid else None,
        "subject_org": org,
        "not_after": datetime.now(UTC) + timedelta(days=days_left) if valid else None,
    }


@pytest.fixture
def fake_cert(monkeypatch):
    holder = {"value": cert()}

    async def _fetch(host, timeout=8.0):
        return holder["value"]

    monkeypatch.setattr(tls_security, "fetch_certificate", _fetch)
    return holder


async def test_secure_site_passes(make_ctx, respx_mock, fake_cert):
    fake_cert["value"] = cert(org="Rossi Moda S.r.l.")
    respx_mock.get("https://shop.example.it/").respond(200, text="ok", headers=GOOD_HEADERS)
    respx_mock.get("http://shop.example.it/").respond(
        301, headers={"Location": "https://shop.example.it/"}
    )
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.PASS and r.score == 100
    assert r.data["http_redirect"] is True
    assert r.data["cert_org"] == "Rossi Moda S.r.l."


async def test_missing_redirect_and_headers_warns(make_ctx, respx_mock, fake_cert):
    fake_cert["value"] = cert(days_left=5)
    respx_mock.get("https://shop.example.it/").respond(200, text="ok")
    respx_mock.get("http://shop.example.it/").respond(200, text="plain")
    r = await CHECK.run(make_ctx("shop.example.it"))
    # 100 - 20 (no redirect) - 10 (expiring) - 15 HSTS - 3*5 other headers
    assert r.status == Status.WARN and r.score == 40
    assert r.data["http_redirect"] is False
    assert r.data["security_headers"]["Strict-Transport-Security"] is False


async def test_http_not_served_is_neutral(make_ctx, respx_mock, fake_cert):
    respx_mock.get("https://shop.example.it/").respond(200, text="ok", headers=GOOD_HEADERS)
    respx_mock.get("http://shop.example.it/").mock(side_effect=httpx.ConnectError("closed"))
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.PASS and r.score == 100
    assert r.data["http_redirect"] is None


async def test_invalid_certificate_fails(make_ctx, respx_mock, fake_cert):
    fake_cert["value"] = cert(valid=False, error="certificate has expired")
    respx_mock.get("https://shop.example.it/").mock(side_effect=httpx.ConnectError("ssl"))
    respx_mock.get("http://shop.example.it/").respond(200, text="plain")
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.FAIL and r.score == 0
    assert r.data["cert_error"] == "certificate has expired"


async def test_no_https_fails(make_ctx, respx_mock, fake_cert):
    fake_cert["value"] = None
    respx_mock.get("https://shop.example.it/").mock(side_effect=httpx.ConnectError("refused"))
    respx_mock.get("http://shop.example.it/").respond(200, text="plain")
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.FAIL
    assert r.data["https"] is False
