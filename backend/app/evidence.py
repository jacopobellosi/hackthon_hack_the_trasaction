"""Prova di autorizzazione (authorization evidence).

Per ogni ordine produce una ricevuta firmata Ed25519 dalla piattaforma che contiene:
mandato in vigore, consenso dell'utente sui termini esatti (hash), eventuale step-up,
firme del merchant verificate, riferimento del pagamento e il tratto di registro
(a catena di hash) che lo dimostra. Banca o negozio la verificano in caso di
contestazione: e' la prova che oggi manca nei chargeback degli acquisti fatti da agenti.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from . import audit, registry
from .config import DATA, MANDATE

KEY_DIR = DATA / "merchant_keys"
KEY_DIR.mkdir(parents=True, exist_ok=True)
_KEY_FILE = KEY_DIR / "platform.key"


def _key() -> Ed25519PrivateKey:
    if _KEY_FILE.exists():
        return serialization.load_pem_private_key(_KEY_FILE.read_bytes(), password=None)
    k = Ed25519PrivateKey.generate()
    _KEY_FILE.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    return k


KEY = _key()
PUBLIC_KEY_PEM = KEY.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _canon(x: dict) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=str).encode()


def build(order: dict) -> dict:
    evs = [e for e in audit.events() if order["seq_from"] <= e["seq"] <= order["seq_to"]
           and e["chat_id"] == order["chat_id"]]
    consent = next((e for e in evs if e["event"] == "order_authorised"), None)
    step_up = next((e for e in evs if e["event"] == "step_up_passed"), None)
    decision = next((e for e in evs if e["event"].startswith("decision_")), None)
    requester = next((e for e in evs if e["event"] in ("message", "external_agent_request")), None)
    payload = {
        "type": "agent_purchase_authorization_proof/v1",
        "issued_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "order": {k: order[k] for k in ("order_id", "merchant_id", "sku", "name", "quantity", "total",
                                         "payment_reference", "date")},
        "initiated_by": order.get("initiated_by", "user_via_agent"),
        "mandate": {k: MANDATE[k] for k in ("id", "max_per_order", "max_per_month", "step_up_above",
                                             "price_tolerance_pct", "allowed_merchants")},
        "original_request": requester["data"] if requester else None,
        "human_consent": consent and {"ts": consent["ts"], **consent["data"]},
        "strong_verification": step_up and {"ts": step_up["ts"], **step_up["data"]},
        "risk_decision": decision and decision["data"],
        "merchant_signatures_verified": all(
            "signature_ok" in e["event"] for e in evs if e["actor"] == "merchant"),
        "audit_trail": {"from_seq": order["seq_from"], "to_seq": order["seq_to"],
                        "hashes": [e["hash"] for e in evs], "chain_integrity": audit.verify()},
    }
    sig = base64.b64encode(KEY.sign(_canon(payload))).decode()
    return {"payload": payload, "signature": sig, "public_key": PUBLIC_KEY_PEM}


def verify(proof: dict) -> bool:
    try:
        KEY.public_key().verify(base64.b64decode(proof["signature"]), _canon(proof["payload"]))
        return True
    except Exception:  # noqa: BLE001
        return False


def resolve_dispute(order: dict, reason: str) -> dict:
    """Simula la valutazione di una contestazione da parte di banca/negozio."""
    proof = build(order)
    p = proof["payload"]
    checks = {
        "firma della prova valida": verify(proof),
        "registro integro (nessuna manomissione)": p["audit_trail"]["chain_integrity"]["ok"],
        "consenso umano sui termini esatti": bool(p["human_consent"])
            and p["human_consent"]["terms"]["total"] == order["total"]
            and p["human_consent"]["terms"]["sku"] == order["sku"],
        "entro i limiti del mandato": order["total"] <= MANDATE["max_per_order"]
            and order["merchant_id"] in MANDATE["allowed_merchants"],
        "firme del merchant verificate": p["merchant_signatures_verified"],
    }
    ok = all(checks.values())
    outcome = ("RESPINTA: l'acquisto risulta autorizzato dall'utente. Il chargeback non e' dovuto."
               if ok else "ACCOLTA: l'autorizzazione non e' dimostrabile. Rimborso all'utente.")
    registry.record_dispute(order["merchant_id"], upheld=not ok)
    audit.record("bank", "dispute_resolved", {"order_id": order["order_id"], "reason": reason,
                                              "checks": checks, "outcome": outcome}, order["chat_id"])
    return {"order_id": order["order_id"], "reason": reason, "checks": checks,
            "outcome": outcome, "proof": proof}
