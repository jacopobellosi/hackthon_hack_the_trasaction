"""KYM — Know Your Merchant per agenti AI.

Gli standard attuali verificano l'agente ("e' legittimo?") e l'utente ("ha approvato?").
Nessuno verifica il NEGOZIO che l'agente sta per pagare. KYM risponde a tre domande:

  1. Il negozio e' reale?      P.IVA (VIES), eta' e somiglianza del dominio, IBAN intestato
                               alla stessa azienda (VoP), chiave ACP pubblicata sul dominio.
  2. Il checkout e' onesto?    l'offerta vista dall'agente == quello che il negozio incassa?
                               costi fantasma, sovrapprezzo, prodotto sostituito.
  3. Com'e' andata agli altri? reputazione dal registro aperto (solo pagamenti verificati).

Esito: proceed / ask_user / block + attestazione firmata.
"""
from __future__ import annotations

import base64
import json
from datetime import date
from difflib import SequenceMatcher

import httpx

from . import registry
from .config import DATA, env
from .guardian import verify_payee

KYM = json.loads((DATA / "kym_merchants.json").read_text())
VIES_MODE = env("VIES_MODE", "mock")   # mock | live


def vies_check(vat: str) -> dict:
    """Registro IVA UE. Live: API REST pubblica della Commissione europea."""
    cc, num = vat[:2], vat[2:]
    if VIES_MODE == "live":
        try:
            r = httpx.get(f"https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{num}", timeout=8)
            j = r.json()
            return {"valid": bool(j.get("isValid")), "name": j.get("name"), "source": "VIES live"}
        except Exception as e:  # noqa: BLE001
            print(f"[kym] VIES live non raggiungibile, uso mock: {e!r}")
    m = KYM["vies_mock"].get(vat, {"valid": False, "name": None})
    return {**m, "source": "VIES (simulato)"}


def _lookalike(domain: str) -> str | None:
    base = domain.split(".")[0]
    for brand in KYM["brands"]:
        if brand == domain:
            return None
        b = brand.split(".")[0]
        if SequenceMatcher(None, base, b).ratio() > 0.85:
            return brand
    return None


def verify_merchant(merchant_id: str) -> dict:
    m = KYM["merchants"].get(merchant_id)
    checks: list[dict] = []

    def chk(ok: bool | None, label: str, detail: str, weight: int):
        checks.append({"ok": ok, "label": label, "detail": detail, "weight": weight})

    if not m:
        chk(False, "manifest del negozio", "il negozio non pubblica identita' verificabile", 60)
    else:
        v = vies_check(m["vat"])
        chk(v["valid"], "partita IVA", f"{m['vat']}: {'valida, ' + v['name'] if v['valid'] else 'NON valida'} ({v['source']})", 50)
        age = (date.today() - date.fromisoformat(m["domain_created"])).days
        chk(age > 90, "eta' del dominio", f"{m['domain']} registrato {age} giorni fa", 25)
        look = _lookalike(m["domain"])
        chk(look is None, "dominio originale", f"somiglia a {look} (possibile clone)" if look else "nessun marchio imitato", 40)
        vop = verify_payee(m["iban"], m["legal_name"])
        chk(vop["result"] == "match", "IBAN intestato al negozio",
            f"IBAN ...{m['iban'][-6:]} intestato a {vop['real_name'] or 'sconosciuto'}", 50)
        chk(m["acp_key_published"], "chiave ACP sul dominio",
            "firma del checkout legata al dominio" if m["acp_key_published"] else "nessuna chiave pubblicata: le risposte non sono attribuibili", 20)
    rep = registry.merchant_score(merchant_id)
    if rep["score"] is None:
        chk(False, "reputazione", "nessun pagamento verificato nel registro aperto", 20)
    else:
        chk(rep["status"] in ("affidabile",), "reputazione",
            f"{rep['score']}/100, {rep['paid_orders']} ordini verificati, {rep['disputes_upheld']} contestazioni accolte",
            40 if rep["status"] == "rischioso" else 15)
    risk = sum(c["weight"] for c in checks if c["ok"] is False)
    decision = "block" if risk >= 60 else "ask_user" if risk >= 20 else "proceed"
    return {"merchant_id": merchant_id, "domain": m and m["domain"], "legal_name": m and m["legal_name"],
            "decision": decision, "risk": risk, "checks": checks, "reputation": rep}


def check_checkout(offer: dict, session: dict) -> dict:
    """offer = cio' che l'agente ha mostrato all'utente; session = checkout firmato del negozio."""
    issues = []
    if session.get("sku") != offer["sku"]:
        issues.append({"type": "silent_downgrade", "text":
                       f"prodotto sostituito: offerto '{offer.get('name', offer['sku'])}', al checkout '{session.get('name')}'"})
    if session.get("unit_price", 0) > offer["unit_price"] + 0.001:
        issues.append({"type": "overcharge", "text":
                       f"prezzo al checkout {session['unit_price']:.2f} invece di {offer['unit_price']:.2f}"})
    for li in session.get("line_items", []):
        if li["type"] != "product":
            issues.append({"type": "phantom_fee", "text": f"voce mai mostrata nell'offerta: '{li['name']}' +{li['amount']:.2f} EUR"})
    expected = round(offer["unit_price"] * offer["quantity"], 2)
    if abs(session.get("total", 0) - expected) > 0.01 and not issues:
        issues.append({"type": "total_mismatch", "text": f"totale {session.get('total')} invece di {expected}"})
    return {"honest": not issues, "issues": issues, "expected_total": expected, "charged_total": session.get("total")}


def attestation(result: dict) -> dict:
    from .evidence import KEY, _canon
    payload = {"type": "kym_attestation/v1", "issued": date.today().isoformat(), **result}
    return {"payload": payload, "signature": base64.b64encode(KEY.sign(_canon(payload))).decode()}
