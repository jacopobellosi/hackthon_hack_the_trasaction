import httpx
import pytest

from app.checks.piva_presence import PivaPresence, company_name_near, find_vat_numbers
from app.core.models import Status

CHECK = PivaPresence()


def html(body: str, lang: str = "it") -> str:
    return f'<html lang="{lang}"><head><title>Shop</title></head><body>{body}</body></html>'


@pytest.mark.parametrize(
    ("text", "expected", "valid", "hint"),
    [
        (
            "© 2025 Rossi Moda S.r.l. - P.IVA 00488410010",
            "IT00488410010",
            True,
            "Rossi Moda S.r.l.",
        ),
        ("Copyright TIM S.p.A. Partita IVA: IT 00488410010", "IT00488410010", True, "TIM S.p.A."),
        (
            "Bianchi Elettronica srl, Partita Iva 00488 410 010",
            "IT00488410010",
            True,
            "Bianchi Elettronica srl",
        ),
        ("Zalando SE, Berlin. VAT ID: DE 260543043", "DE260543043", True, "Zalando SE"),
        ("P.IVA: 12345678903", "IT12345678903", False, None),
        ("Tel 02 1234 5678 IT00488410010", "IT00488410010", True, None),
    ],
)
def test_find_vat_numbers(text, expected, valid, hint):
    cands = find_vat_numbers(text)
    assert cands[0].full == expected
    assert cands[0].valid is valid
    assert company_name_near(text, cands[0].pos) == hint


async def test_piva_in_footer(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").respond(
        200, text=html("<footer>© 2025 Rossi Moda S.r.l. – P.IVA 00488410010</footer>")
    )
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.PASS and r.score == 100
    assert r.data["piva"] == "00488410010"
    assert r.data["country"] == "IT"
    assert r.data["company_name_hint"] == "Rossi Moda S.r.l."
    assert r.data["found_on"] == "https://shop.example.it/"


async def test_piva_on_legal_page(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").respond(
        200, text=html('<a href="/note-legali">Note legali</a><a href="/blog">Blog</a>')
    )
    respx_mock.get("https://shop.example.it/note-legali").respond(
        200, text=html("Rossi Moda S.r.l. Partita IVA IT00488410010")
    )
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.PASS and r.score == 80
    assert r.data["found_on"] == "https://shop.example.it/note-legali"


async def test_piva_from_jsonld(make_ctx, respx_mock):
    ld = '{"@type": "Organization", "legalName": "Rossi Moda S.r.l.", "vatID": "IT00488410010"}'
    respx_mock.get("https://shop.example.it/").respond(
        200, text=html(f'<script type="application/ld+json">{ld}</script>')
    )
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.PASS
    assert r.data["piva"] == "00488410010"
    assert r.data["company_name_hint"] == "Rossi Moda S.r.l."


async def test_invalid_checksum_fails(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").respond(200, text=html("P.IVA 12345678903"))
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.FAIL
    assert r.data["piva"] is None
    assert r.data["invalid_piva"] == "12345678903"


async def test_missing_on_italian_site_fails(make_ctx, respx_mock):
    respx_mock.get("https://offerte-pazze.com/").respond(
        200, text=html('<a href="/contatti">Contatti</a> Scarpe in offerta!')
    )
    respx_mock.get("https://offerte-pazze.com/contatti").respond(200, text=html("Scrivici"))
    r = await CHECK.run(make_ctx("offerte-pazze.com"))
    assert r.status == Status.FAIL and r.score == 10
    assert r.data["italian"] is True
    assert r.cap is None


async def test_missing_on_foreign_site_skipped(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.com/").respond(200, text=html("Welcome", lang="en"))
    r = await CHECK.run(make_ctx("shop.example.com"))
    assert r.status == Status.SKIPPED and r.score is None
    assert r.data["not_applicable"] is True


async def test_missing_on_known_brand_warns(make_ctx, respx_mock):
    respx_mock.get("https://zalando.it/").respond(200, text=html("Moda online"))
    r = await CHECK.run(make_ctx("zalando.it"))
    assert r.status == Status.WARN
    assert r.data["known_brand"] == "Zalando"


async def test_foreign_eu_vat(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.de/").respond(
        200, text=html("Example GmbH · USt-IdNr. / VAT ID: DE 260543043", lang="de")
    )
    r = await CHECK.run(make_ctx("shop.example.de"))
    assert r.status == Status.PASS
    assert r.data["country"] == "DE" and r.data["piva"] == "260543043"


async def test_homepage_unreachable_errors(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").mock(side_effect=httpx.ConnectError("boom"))
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.ERROR


async def test_redirect_to_other_domain_follows_legal_links(make_ctx, respx_mock):
    """shop-esempio.it -> www.shop-esempio.com: links on the .com site are on-site."""
    respx_mock.get("https://shop-esempio.it/").respond(
        301, headers={"Location": "https://www.shop-esempio.com/it-it/"}
    )
    respx_mock.get("https://www.shop-esempio.com/it-it/").respond(
        200,
        text=html(
            '<a href="/it-it/note-legali">Note legali</a>'
            '<a href="https://other.example.org/legal">Partner legal</a>'
        ),
    )
    legal = respx_mock.get("https://www.shop-esempio.com/it-it/note-legali").respond(
        200, text=html("Esempio Shop S.r.l. – P.IVA 00488410010")
    )
    r = await CHECK.run(make_ctx("shop-esempio.it"))
    assert legal.called
    assert r.status == Status.PASS and r.score == 80
    assert r.data["piva"] == "00488410010"
    assert r.data["found_on"] == "https://www.shop-esempio.com/it-it/note-legali"
    assert r.data["company_name_hint"] == "Esempio Shop S.r.l."


def test_find_links_accepts_redirect_host_only():
    from app.checks._sitecrawl import find_links
    from app.core.context import Page

    p = Page(
        url="https://www.shop-esempio.com/",
        status=200,
        headers={},
        html=(
            '<a href="/contatti">Contatti</a>'
            '<a href="https://shop-esempio.it/privacy">Privacy</a>'
            '<a href="https://evil.example.org/contatti">Contatti</a>'
        ),
    )
    assert find_links(p, ["contatti", "privacy"], "shop-esempio.it") == [
        "https://www.shop-esempio.com/contatti",
        "https://shop-esempio.it/privacy",
    ]
