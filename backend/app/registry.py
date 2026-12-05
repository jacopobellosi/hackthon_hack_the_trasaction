"""Registro aperto della reputazione di negozi e IBAN.

Regole che lo rendono difendibile:
  - entra solo cio' che ha dietro un pagamento reale (prova firmata) o la segnalazione
    di una banca aderente: niente recensioni finte, niente ordini gonfiati;
  - si valutano NEGOZI e CONTI, non persone: nessun profilo dei consumatori;
  - API pubblica in lettura: agenti, banche e utenti vedono lo stesso punteggio.
"""
from __future__ import annotations

import json
from datetime import date

from .config import DATA

_db = json.loads((DATA / "registry_seed.json").read_text())
MERCHANTS: dict = _db["merchants"]
IBANS: dict = _db["ibans"]
MIN_HISTORY = 50


def merchant_score(merchant_id: str) -> dict:
    m = MERCHANTS.get(merchant_id)
    if not m:
        return {"merchant_id": merchant_id, "status": "sconosciuto", "score": None,
                "note": "nessun pagamento verificato nel registro"}
    n = m["paid_orders"]
    # media bayesiana: un negozio nuovo parte da 70 e si muove con lo storico
    prior_n, prior = 30, 0.7
    ok_rate = (m["delivered"] - m["disputes_upheld"] + prior * prior_n) / (n + prior_n)
    score = max(0, min(100, round(ok_rate * 100)))
    age = (date.today() - date.fromisoformat(m["first_seen"])).days
    status = ("rischioso" if score < 50 else "storico insufficiente" if n < MIN_HISTORY else
              "affidabile" if score >= 90 else "attenzione" if score >= 70 else "rischioso")
    return {"merchant_id": merchant_id, "name": m["name"], "score": score, "status": status,
            "paid_orders": n, "delivered": m["delivered"], "disputes_upheld": m["disputes_upheld"],
            "days_in_registry": age, "independent_buyers": m["participants"]}


def iban_reputation(iban: str) -> dict:
    iban = iban.replace(" ", "").upper()
    e = IBANS.get(iban, {"reports": [], "verified_payments": 0})
    banks = sorted({r["bank"] for r in e["reports"]})
    status = ("segnalato" if len(e["reports"]) >= 2 else
              "consolidato" if e["verified_payments"] >= 50 else "nessuno storico")
    return {"iban": iban, "status": status, "reports": len(e["reports"]), "reporting_banks": banks,
            "schemes": sorted({r["type"] for r in e["reports"]}), "verified_payments": e["verified_payments"]}


def record_order(merchant_id: str, name: str):
    m = MERCHANTS.setdefault(merchant_id, {"name": name, "first_seen": date.today().isoformat(),
                                           "paid_orders": 0, "delivered": 0, "disputes_upheld": 0,
                                           "participants": 0})
    m["paid_orders"] += 1
    m["delivered"] += 1
    m["participants"] += 1


def record_dispute(merchant_id: str, upheld: bool):
    if upheld and merchant_id in MERCHANTS:
        MERCHANTS[merchant_id]["disputes_upheld"] += 1


def report_iban(iban: str, bank: str, scheme: str):
    e = IBANS.setdefault(iban.replace(" ", "").upper(), {"reports": [], "verified_payments": 0})
    e["reports"].append({"bank": bank, "date": date.today().isoformat(), "type": scheme})


def record_iban_payment(iban: str):
    e = IBANS.setdefault(iban.replace(" ", "").upper(), {"reports": [], "verified_payments": 0})
    e["verified_payments"] += 1


def snapshot() -> dict:
    return {"merchants": [merchant_score(k) for k in MERCHANTS],
            "ibans": [iban_reputation(k) for k in IBANS]}


def reload_demo():
    """SOLO DEMO: torna ai dati iniziali (bottone Reset)."""
    d = json.loads((DATA / "registry_seed.json").read_text())
    MERCHANTS.clear(); MERCHANTS.update(d["merchants"])
    IBANS.clear(); IBANS.update(d["ibans"])
