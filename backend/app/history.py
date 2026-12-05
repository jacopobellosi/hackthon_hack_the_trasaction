"""Storico acquisti: ricevute email (sintetiche) + movimenti bancari (OBP)."""
from __future__ import annotations

import json
import unicodedata
from datetime import date

from .config import DATA


def receipts() -> list[dict]:
    items = json.loads((DATA / "emails.json").read_text())
    return sorted(items, key=lambda r: r["date"], reverse=True)


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()


def last_purchase(purchase_id: str | None = None, hint: str = "") -> dict | None:
    rs = receipts()
    if purchase_id:
        return next((r for r in rs if r["id"] == purchase_id), None)
    hint = _norm(hint)
    for r in rs:
        text = _norm(r["product"] + " " + r["merchant_id"] + " " + r["body"])
        if any(w.strip(".,!?'") in text for w in hint.replace("'", " ").split() if len(w) > 3):
            return r
    return None


def recurring_summary() -> list[dict]:
    """Raggruppa per SKU: quante volte, ogni quanti giorni (per la dashboard)."""
    by_sku: dict[str, list[dict]] = {}
    for r in receipts():
        by_sku.setdefault(r["sku"], []).append(r)
    out = []
    for sku, rs in by_sku.items():
        ds = sorted(date.fromisoformat(r["date"]) for r in rs)
        gaps = [(b - a).days for a, b in zip(ds, ds[1:])]
        out.append({"sku": sku, "product": rs[0]["product"], "merchant_id": rs[0]["merchant_id"],
                    "count": len(rs), "last": ds[-1].isoformat(),
                    "every_days": round(sum(gaps) / len(gaps)) if gaps else None})
    return out
