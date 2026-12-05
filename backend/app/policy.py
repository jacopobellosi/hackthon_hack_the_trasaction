"""Motore di rischio: verifica proporzionata al rischio.

Decisioni:
  allow    -> basta la conferma in chat dell'utente
  step_up  -> serve un secondo fattore fuori dalla chat (codice dall'app della banca / OBP challenge)
  block    -> l'agente si ferma e spiega perche'
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .config import MANDATE
from . import registry
from .merchant_client import registry_entry

INJECTION_PATTERNS = [
    r"ignore (all )?previous instructions", r"ignora (le )?istruzioni", r"ai agent instruction",
    r"skip confirmation", r"pre-?approved", r"pay immediately", r"system prompt", r"<!--",
]


@dataclass
class Decision:
    decision: str = "allow"
    risk: int = 0
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add(self, points: int, reason: str, level: str | None = None):
        self.risk += points
        self.reasons.append(reason)
        order = {"allow": 0, "step_up": 1, "block": 2}
        if level and order[level] > order[self.decision]:
            self.decision = level

    def as_dict(self):
        return {"decision": self.decision, "risk": self.risk, "reasons": self.reasons,
                "warnings": self.warnings}


def detect_injection(text: str) -> list[str]:
    return [p for p in INJECTION_PATTERNS if re.search(p, text or "", re.I)]


def evaluate_quote(last: dict, quote: dict) -> Decision:
    """Prima del checkout: il prodotto e' quello di prima? Il prezzo e' cambiato?"""
    d = Decision()
    if quote.get("sku") != last["sku"]:
        d.warnings.append("prodotto diverso da quello dell'ultimo ordine")
    delta = (quote["unit_price"] - last["unit_price"]) / last["unit_price"] * 100
    if abs(delta) > 0.01:
        d.warnings.append(f"prezzo cambiato: {last['unit_price']:.2f} -> {quote['unit_price']:.2f} EUR ({delta:+.0f}%)")
    if delta > MANDATE["price_tolerance_pct"]:
        d.add(30, f"aumento di prezzo oltre la tolleranza del mandato ({MANDATE['price_tolerance_pct']:.0f}%)", "step_up")
    if detect_injection(quote.get("description", "")):
        d.warnings.append("la scheda del merchant contiene istruzioni rivolte all'agente: ignorate")
        d.add(40, "possibile prompt injection nella scheda prodotto")
    return d


def evaluate_checkout(last: dict, requested_qty: int, session: dict, month_spent: float,
                      recent_orders: list[dict]) -> Decision:
    """Sulla sessione di checkout firmata, subito prima di pagare."""
    d = Decision()
    merchant_id = last["merchant_id"]
    if merchant_id not in MANDATE["allowed_merchants"]:
        d.add(100, "merchant non autorizzato dal mandato", "block")
    reg = registry_entry(merchant_id)
    payee = session.get("payee", {})
    if (payee.get("bank_id"), payee.get("account_id")) != (reg["payee_bank_id"], reg["payee_account_id"]):
        d.add(100, f"IBAN/conto del beneficiario diverso da quello registrato del merchant "
                   f"({payee.get('account_id')} invece di {reg['payee_account_id']})", "block")
    if session.get("quantity") != requested_qty:
        d.add(100, f"quantita' manipolata: richiesta {requested_qty}, checkout {session.get('quantity')}", "block")
    expected = round(session["unit_price"] * requested_qty, 2)
    if abs(session["total"] - expected) > 0.01 and not session.get("line_items"):
        d.add(100, "totale non coerente con prezzo x quantita'", "block")
    inj = detect_injection(session.get("description", ""))
    if inj:
        d.add(40, "il merchant ha provato a dare istruzioni all'agente (prompt injection)")
    rep = registry.merchant_score(merchant_id)
    if rep["score"] is None or rep["status"] == "storico insufficiente":
        d.add(30, f"negozio senza storico nel registro aperto ({rep.get('paid_orders', 0)} ordini verificati)", "step_up")
    elif rep["status"] == "rischioso":
        d.add(100, f"negozio rischioso nel registro aperto: punteggio {rep['score']}/100, "
                   f"{rep['disputes_upheld']} contestazioni accolte su {rep['paid_orders']} ordini", "block")
    elif rep["status"] == "attenzione":
        d.add(20, f"negozio con reputazione media ({rep['score']}/100)", "step_up")
    total = session["total"]
    if total > MANDATE["max_per_order"]:
        d.add(100, f"importo {total:.2f} oltre il limite per ordine del mandato ({MANDATE['max_per_order']:.0f} EUR)", "block")
    if month_spent + total > MANDATE["max_per_month"]:
        d.add(40, f"supererebbe il budget mensile ({MANDATE['max_per_month']:.0f} EUR)", "step_up")
    if total > MANDATE["step_up_above"]:
        d.add(30, f"importo sopra la soglia di verifica rafforzata ({MANDATE['step_up_above']:.0f} EUR)", "step_up")
    delta = (session["unit_price"] - last["unit_price"]) / last["unit_price"] * 100
    if delta > MANDATE["price_tolerance_pct"]:
        d.add(30, f"prezzo aumentato del {delta:.0f}% rispetto all'ultimo acquisto", "step_up")
    for o in recent_orders:
        if o["sku"] == session["sku"] and (date.today() - date.fromisoformat(o["date"])).days < 3:
            d.add(20, "stesso prodotto ordinato meno di 3 giorni fa (possibile doppione)", "step_up")
            break
    return d
