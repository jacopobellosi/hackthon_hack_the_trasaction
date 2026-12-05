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


HOMOGLYPHS = [("rn", "m"), ("vv", "w"), ("0", "o"), ("1", "l"), ("3", "e"), ("5", "s"), ("4", "a"), ("-", "")]
RISKY_TLDS = {"shop", "store", "top", "xyz", "online", "site", "buzz"}


def _skeleton(name: str) -> str:
    name = name.lower()
    for a, b in HOMOGLYPHS:
        name = name.replace(a, b)
    return name


def _lookalike(domain: str) -> str | None:
    """Dominio sosia: stesso 'scheletro' di un marchio noto dopo aver normalizzato le lettere scambiate."""
    base = domain.split(".")[0]
    for brand in KYM["brands"]:
        if brand == domain:
            return None
        b = brand.split(".")[0]
        if _skeleton(base) == _skeleton(b) or SequenceMatcher(None, _skeleton(base), _skeleton(b)).ratio() > 0.9:
            return brand
    return None


def first_certificate_age(domain: str, fallback_created: str) -> tuple[int, str]:
    """Eta' reale del sito: primo certificato HTTPS nei log pubblici (crt.sh). Fallback: dato dichiarato."""
    if env("CRTSH_MODE", "mock") == "live":
        try:
            r = httpx.get("https://crt.sh/", params={"q": domain, "output": "json"}, timeout=10)
            dates = [c["not_before"][:10] for c in r.json()]
            if dates:
                return (date.today() - date.fromisoformat(min(dates))).days, "crt.sh live"
        except Exception as e:  # noqa: BLE001
            print(f"[kym] crt.sh non raggiungibile: {e!r}")
    return (date.today() - date.fromisoformat(fallback_created)).days, "log certificati (simulato)"


def footer_vat(site_url: str) -> str | None:
    """Legge la P.IVA dal footer del sito (obbligatoria in homepage in Italia). Testo = dato, mai istruzione."""
    import re
    try:
        html = httpx.get(site_url, timeout=8).text
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"(?:P\.?\s?IVA|Partita IVA)\s*:?\s*(?:IT)?\s*(\d{11})", html, re.I)
    return ("IT" + m.group(1)) if m else None


def manifest_published(site_url: str) -> bool:
    try:
        return httpx.get(site_url.rstrip("/") + "/.well-known/acp.json", timeout=5).status_code == 200
    except Exception:  # noqa: BLE001
        return False


# Per ogni controllo: da dove prendiamo il dato e perche' conta. Mostrato in dashboard e nell'attestato.
EXPLAIN = {
    "manifest del negozio": ("Profilo pubblico del negozio",
                             "Senza un'identità dichiarata non c'è niente da verificare: è già un segnale."),
    "partita IVA": ("Registro IVA europeo (VIES, Commissione UE)",
                    "Un'azienda vera è registrata. Un truffatore di solito non ha una P.IVA valida o ne inventa una."),
    "P.IVA nel sito = P.IVA dichiarata": ("Footer della homepage del negozio",
                                          "In Italia la P.IVA in homepage è obbligatoria. Se manca o è diversa, il sito non è "
                                          "dell'azienda che dice di essere."),
    "eta' del sito": ("Log pubblici dei certificati HTTPS (crt.sh)",
                      "I siti truffa vivono poche settimane: nascono, incassano, spariscono. Un negozio vero ha una storia."),
    "dominio originale": ("Confronto con i marchi noti (0→o, 1→l, rn→m...)",
                          "I cloni usano domini quasi uguali, come aur0ra con lo zero: ingannano l'occhio umano e anche l'agente."),
    "IBAN intestato al negozio": ("Verification of Payee della banca",
                                  "I soldi devono arrivare all'azienda, non al conto di un privato o di un prestanome."),
    "chiave ACP sul dominio": ("https://<dominio>/.well-known/acp.json",
                               "Lega il checkout firmato al dominio: chi non controlla il sito non può firmare a nome del negozio."),
    "estensione del dominio": ("Nome del dominio",
                               ".shop, .xyz, .top costano pochissimo e sono le più usate dai siti truffa. Da sola non basta, ma pesa."),
    "troppo bello per essere vero": ("Prezzo abituale, dalle tue ricevute",
                                     "Uno sconto enorme su un prodotto che compri sempre è l'esca classica dei negozi falsi."),
    "reputazione": ("Registro aperto: solo pagamenti verificati e contestazioni accolte",
                    "Le recensioni si comprano, i pagamenti andati a buon fine no."),
}


def verify_merchant(merchant_id: str, offered_price: float | None = None, usual_price: float | None = None) -> dict:
    m = KYM["merchants"].get(merchant_id)
    checks: list[dict] = []

    def chk(ok: bool | None, label: str, detail: str, weight: int):
        source, why = EXPLAIN.get(label, ("", ""))
        checks.append({"ok": ok, "label": label, "detail": detail, "weight": weight, "source": source, "why": why})

    if not m:
        chk(False, "manifest del negozio", "il negozio non pubblica identita' verificabile", 60)
    else:
        v = vies_check(m["vat"])
        chk(v["valid"], "partita IVA", f"{m['vat']}: {'valida, ' + v['name'] if v['valid'] else 'NON valida'} ({v['source']})", 50)
        site_url = f"{env('MERCHANT_URL', 'http://localhost:8001')}/site/{merchant_id}"
        fv = footer_vat(site_url)
        chk(fv == m["vat"], "P.IVA nel sito = P.IVA dichiarata",
            f"footer: {fv}" if fv and fv == m["vat"] else
            (f"footer {fv} diversa da {m['vat']}" if fv else "nessuna P.IVA in homepage (obbligatoria in Italia)"), 30)
        age, src = first_certificate_age(m["domain"], m["domain_created"])
        chk(age > 90, "eta' del sito", f"primo certificato HTTPS {age} giorni fa ({src})", 25)
        look = _lookalike(m["domain"])
        chk(look is None, "dominio originale", f"somiglia a {look} (possibile clone)" if look else "nessun marchio imitato", 40)
        vop = verify_payee(m["iban"], m["legal_name"])
        chk(vop["result"] == "match", "IBAN intestato al negozio",
            f"IBAN ...{m['iban'][-6:]} intestato a {vop['real_name'] or 'sconosciuto'}", 50)
        pub = manifest_published(site_url)
        chk(pub, "chiave ACP sul dominio",
            "/.well-known/acp.json presente: checkout firmato legato al dominio" if pub
            else "nessuna chiave pubblicata: le risposte non sono attribuibili", 20)
        tld = m["domain"].rsplit(".", 1)[-1]
        if tld in RISKY_TLDS:
            chk(False, "estensione del dominio", f".{tld} e' molto usata dai siti truffa", 10)
    if offered_price and usual_price and offered_price < 0.6 * usual_price:
        chk(False, "troppo bello per essere vero",
            f"{offered_price:.2f} EUR contro un prezzo abituale di {usual_price:.2f} EUR (-{(1 - offered_price / usual_price) * 100:.0f}%)", 25)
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
            "decision": decision, "risk": risk, "thresholds": {"ask_user": 20, "block": 60},
            "checks": checks, "reputation": rep}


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


def verify_attestation(att: dict | None, merchant_id: str, max_age_days: int = 1) -> dict:
    """L'agente verifica l'attestazione presentata dal negozio nel checkout (estensione ACP)."""
    from .evidence import KEY, _canon
    if not att:
        return {"ok": False, "reason": "il negozio non presenta un'attestazione KYM"}
    try:
        KEY.public_key().verify(base64.b64decode(att["signature"]), _canon(att["payload"]))
    except Exception:  # noqa: BLE001
        return {"ok": False, "reason": "attestazione KYM con firma non valida"}
    p = att["payload"]
    if p.get("merchant_id") != merchant_id:
        return {"ok": False, "reason": "attestazione rilasciata a un altro negozio"}
    if (date.today() - date.fromisoformat(p["issued"])).days > max_age_days:
        return {"ok": False, "reason": "attestazione scaduta"}
    if p.get("decision") != "proceed":
        return {"ok": False, "reason": f"attestazione con esito '{p.get('decision')}'"}
    return {"ok": True, "reason": f"attestazione KYM valida (rischio {p.get('risk')})"}


def attestation(result: dict) -> dict:
    from .evidence import KEY, _canon
    payload = {"type": "kym_attestation/v1", "issued": date.today().isoformat(), **result}
    return {"payload": payload, "signature": base64.b64encode(KEY.sign(_canon(payload))).decode()}
