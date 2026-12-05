import pytest

from app.checks.typosquatting import Brand, Finding, Typosquatting, find_lookalike, load_brands
from app.core.models import Status

CHECK = Typosquatting()


@pytest.mark.parametrize(
    ("host", "brand", "technique"),
    [
        ("amazon-offerte.shop", "Amazon", "brand name plus extra words"),
        ("amazon.shop", "Amazon", "same name, different domain ending"),
        ("arnazon.it", "Amazon", "lookalike characters"),
        ("amaz0n.it", "Amazon", "lookalike characters"),
        ("xn--mazon-3ve.it", "Amazon", "internationalised (punycode) homoglyphs"),
        ("zalandoo.it", "Zalando", "typo of the brand name"),
        ("mediaword.it", "MediaWorld", "typo of the brand name"),
        ("nike-outlet-italia.com", "Nike", "brand name plus extra words"),
        ("paypa1.com", "PayPal", "lookalike characters"),
        ("paypal.com.secure-login.net", "PayPal", "brand name in subdomain"),
        ("poste-spedizioni.com", "Poste Italiane", "brand name plus extra words"),
        ("decathlonsaldi.it", "Decathlon", "brand name plus extra words"),
    ],
)
def test_lookalikes(host, brand, technique):
    res = find_lookalike(host, load_brands())
    assert isinstance(res, Finding)
    assert res.brand.name == brand
    assert res.technique == technique


@pytest.mark.parametrize("host", ["amazon.it", "www.amazon.co.uk", "it.shein.com", "unieuro.it"])
def test_official_domains(host):
    assert isinstance(find_lookalike(host, load_brands()), Brand)


@pytest.mark.parametrize(
    "host",
    ["rossimoda.it", "consegnasubito.it", "apply.it", "prado.it", "teatro.it", "stripes.it"],
)
def test_unrelated_domains(host):
    assert find_lookalike(host, load_brands()) is None


async def test_run_lookalike_caps(make_ctx):
    r = await CHECK.run(make_ctx("amazon-offerte.shop"))
    assert r.status == Status.FAIL and r.cap == 20 and r.score == 0
    assert r.data == {
        "lookalike": True,
        "brand": "Amazon",
        "brand_domain": "amazon.it",
        "technique": "brand name plus extra words",
    }


async def test_run_official_passes(make_ctx):
    r = await CHECK.run(make_ctx("www.amazon.it"))
    assert r.status == Status.PASS and r.cap is None
    assert r.data["official_brand"] == "Amazon"


async def test_run_clean_passes(make_ctx):
    r = await CHECK.run(make_ctx("rossimoda.it"))
    assert r.status == Status.PASS and r.score == 100 and r.data["lookalike"] is False
