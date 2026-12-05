import httpx

from app.checks.payment_methods import PaymentMethods, detect_methods
from app.core.context import Page
from app.core.models import Status

CHECK = PaymentMethods()


def page(body: str) -> str:
    return f'<html lang="it"><body>{body}</body></html>'


def test_refund_bonifico_is_not_a_payment_method():
    p = Page(
        url="https://x.it/",
        status=200,
        headers={},
        html=page("Metodi di pagamento: Visa, PayPal. Il rimborso avverrà tramite bonifico."),
    )
    assert set(detect_methods(p)) == {"card", "paypal"}


def test_markup_detection():
    p = Page(
        url="https://x.it/",
        status=200,
        headers={},
        html=page('<script src="https://js.stripe.com/v3/"></script>Checkout'),
    )
    assert "stripe" in detect_methods(p)


async def test_only_irreversible_fails(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").respond(
        200,
        text=page(
            '<a href="/pagamenti">Pagamenti</a> Offerte -80%! '
            "Pagamento solo con bonifico bancario o ricarica Postepay."
        ),
    )
    respx_mock.get("https://shop.example.it/pagamenti").respond(
        200, text=page("Accettiamo pagamenti in Bitcoin e USDT.")
    )
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.FAIL and r.score == 15
    assert set(r.data["irreversible"]) == {"bank_transfer", "postepay_topup", "crypto"}
    assert r.data["protected"] == []


async def test_protected_methods_pass(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").respond(
        200,
        text=page(
            "Paga in sicurezza con Visa, Mastercard, PayPal, Klarna o Scalapay. Contrassegno disponibile."
        ),
    )
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.PASS and r.score == 100
    assert {"card", "paypal", "klarna", "scalapay", "cash_on_delivery"} <= set(r.data["methods"])


async def test_mixed_methods_pass_lower(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").respond(
        200, text=page("Metodi di pagamento: carta di credito, PayPal, bonifico bancario.")
    )
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.PASS and r.score == 85
    assert r.data["irreversible"] == ["bank_transfer"]


async def test_nothing_disclosed_warns(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").respond(200, text=page("Benvenuti nel negozio"))
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.WARN and r.score == 60
    assert r.data["methods"] == []


async def test_homepage_unreachable_errors(make_ctx, respx_mock):
    respx_mock.get("https://shop.example.it/").mock(side_effect=httpx.ConnectError("x"))
    r = await CHECK.run(make_ctx("shop.example.it"))
    assert r.status == Status.ERROR
