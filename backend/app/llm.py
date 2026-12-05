"""Comprensione della richiesta dell'utente.

Con ANTHROPIC_API_KEY usa Claude con structured output; senza chiave (o se la
chiamata fallisce) usa un parser euristico, cosi' la demo non si rompe mai.

Principio di sicurezza: l'LLM vede SOLO il messaggio dell'utente e lo storico.
Il testo che arriva dal merchant non viene mai passato all'LLM come istruzione.
"""
from __future__ import annotations

import json
import re
from typing import Literal, Optional

from pydantic import BaseModel

from . import history
from .config import ANTHROPIC_API_KEY, LLM_MODEL


class Intent(BaseModel):
    kind: Literal["reorder", "status", "other"]
    purchase_id: Optional[str] = None
    quantity: int = 1
    note: str = ""


YES = {"si", "sì", "ok", "confermo", "conferma", "vai", "yes", "procedi", "certo"}
NO = {"no", "annulla", "stop", "lascia stare", "cancel"}


def is_yes(text: str) -> bool:
    return text.strip().lower().strip("!. ") in YES


def is_no(text: str) -> bool:
    return text.strip().lower().strip("!. ") in NO


def _heuristic(text: str) -> Intent:
    t = text.lower()
    if any(k in t for k in ("stato", "ordini", "registro", "log")):
        return Intent(kind="status")
    if any(k in t for k in ("compra", "comprami", "ordina", "riordina", "prendi", "come l'ultima", "come la settimana")):
        r = history.last_purchase(hint=t)
        m = re.search(r"\b(\d{1,2})\b", t)
        return Intent(kind="reorder", purchase_id=r["id"] if r else None,
                      quantity=int(m.group(1)) if m else 1)
    return Intent(kind="other")


def parse_intent(text: str) -> Intent:
    if not ANTHROPIC_API_KEY:
        return _heuristic(text)
    try:
        import anthropic

        client = anthropic.Anthropic()
        catalog = [{"purchase_id": r["id"], "product": r["product"], "merchant": r["merchant_id"],
                    "date": r["date"], "quantity": r["quantity"]} for r in history.receipts()]
        system = (
            "Sei il modulo di comprensione di un assistente che RIORDINA acquisti gia' fatti dall'utente. "
            "Classifica il messaggio: 'reorder' se chiede di ricomprare qualcosa, 'status' se chiede "
            "lo stato degli ordini o il registro, altrimenti 'other'. Se 'reorder', scegli il purchase_id "
            "piu' recente dello storico che corrisponde alla richiesta (null se nessuno corrisponde) e la "
            "quantita' richiesta (default: la stessa dell'ultima volta). Non inventare prodotti."
        )
        resp = client.messages.parse(
            model=LLM_MODEL,
            max_tokens=2000,
            output_config={"effort": "low"},
            system=system,
            messages=[{"role": "user", "content":
                       f"Storico acquisti:\n{json.dumps(catalog, ensure_ascii=False)}\n\nMessaggio utente: {text}"}],
            output_format=Intent,
        )
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            return _heuristic(text)
        return resp.parsed_output
    except Exception as e:  # la demo non deve mai cadere per l'LLM
        print(f"[llm] fallback euristico: {e!r}")
        return _heuristic(text)
