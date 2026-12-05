"""safe_browsing and urlhaus."""

import json

from app.checks.safe_browsing import API_URL as SB_URL
from app.checks.safe_browsing import SafeBrowsing
from app.checks.urlhaus import API_URL as UH_URL
from app.checks.urlhaus import Urlhaus
from app.config import Settings
from app.core.models import Status

SB = SafeBrowsing()
UH = Urlhaus()
KEYS = Settings(_env_file=None, google_safe_browsing_key="test-key", urlhaus_auth_key="test-auth")


# -- Safe Browsing ------------------------------------------------------------


async def test_sb_skipped_without_key(make_ctx):
    r = await SB.run(make_ctx("shop.example.it"))
    assert r.status == Status.SKIPPED


async def test_sb_not_listed(make_ctx, respx_mock):
    route = respx_mock.post(SB_URL, params={"key": "test-key"}).respond(200, json={})
    r = await SB.run(make_ctx("shop.example.it", settings=KEYS))
    assert r.status == Status.PASS and r.score == 100 and r.cap is None
    sent = json.loads(route.calls.last.request.content)
    urls = [e["url"] for e in sent["threatInfo"]["threatEntries"]]
    assert "https://shop.example.it/" in urls and "http://shop.example.it/" in urls


async def test_sb_listed_caps(make_ctx, respx_mock):
    respx_mock.post(SB_URL).respond(
        200,
        json={
            "matches": [
                {
                    "threatType": "SOCIAL_ENGINEERING",
                    "platformType": "ANY_PLATFORM",
                    "threat": {"url": "https://shop.example.it/"},
                }
            ]
        },
    )
    r = await SB.run(make_ctx("shop.example.it", settings=KEYS))
    assert r.status == Status.FAIL and r.cap == 10 and r.score == 0
    assert r.data["threats"] == ["SOCIAL_ENGINEERING"]


async def test_sb_api_error(make_ctx, respx_mock):
    respx_mock.post(SB_URL).respond(400, json={"error": {"code": 400}})
    r = await SB.run(make_ctx("shop.example.it", settings=KEYS))
    assert r.status == Status.ERROR


# -- URLhaus ------------------------------------------------------------------


async def test_uh_skipped_without_key(make_ctx):
    r = await UH.run(make_ctx("shop.example.it"))
    assert r.status == Status.SKIPPED


async def test_uh_not_listed(make_ctx, respx_mock):
    route = respx_mock.post(UH_URL).respond(200, json={"query_status": "no_results"})
    r = await UH.run(make_ctx("www.shop.example.it", settings=KEYS))
    assert r.status == Status.PASS
    req = route.calls.last.request
    assert req.headers["Auth-Key"] == "test-auth"
    assert req.content == b"host=shop.example.it"


async def test_uh_online_malware_caps(make_ctx, respx_mock):
    respx_mock.post(UH_URL).respond(
        200,
        json={
            "query_status": "ok",
            "urlhaus_reference": "https://urlhaus.abuse.ch/host/shop.example.it/",
            "firstseen": "2026-11-30 10:00:00 UTC",
            "url_count": "2",
            "blacklists": {"spamhaus_dbl": "not listed", "surbl": "not listed"},
            "urls": [
                {"url": "https://shop.example.it/a.exe", "url_status": "online"},
                {"url": "https://shop.example.it/b.exe", "url_status": "offline"},
            ],
        },
    )
    r = await UH.run(make_ctx("shop.example.it", settings=KEYS))
    assert r.status == Status.FAIL and r.cap == 10
    assert r.data["online_count"] == 1


async def test_uh_blocklisted_domain_caps(make_ctx, respx_mock):
    respx_mock.post(UH_URL).respond(
        200,
        json={
            "query_status": "ok",
            "blacklists": {"spamhaus_dbl": "phishing_domain", "surbl": "not listed"},
            "urls": [{"url": "https://shop.example.it/x", "url_status": "offline"}],
        },
    )
    r = await UH.run(make_ctx("shop.example.it", settings=KEYS))
    assert r.status == Status.FAIL and r.cap == 10


async def test_uh_offline_history_fails_with_cap(make_ctx, respx_mock):
    respx_mock.post(UH_URL).respond(
        200,
        json={
            "query_status": "ok",
            "blacklists": {"spamhaus_dbl": "not listed", "surbl": "not listed"},
            "urls": [{"url": "https://shop.example.it/x", "url_status": "offline"}],
        },
    )
    r = await UH.run(make_ctx("shop.example.it", settings=KEYS))
    assert r.status == Status.FAIL and r.cap == 10


async def test_uh_unauthorized_is_error(make_ctx, respx_mock):
    respx_mock.post(UH_URL).respond(401, json={"error": "Unauthorized"})
    r = await UH.run(make_ctx("shop.example.it", settings=KEYS))
    assert r.status == Status.ERROR
