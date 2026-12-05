"""Canale sicuro verso il merchant: ogni risposta deve essere firmata con la chiave
registrata per quel merchant, altrimenti viene scartata."""
from __future__ import annotations

import base64
import json
import uuid

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization

from .config import ROOT, DATA

REGISTRY = json.loads((DATA / "merchant_registry.json").read_text())
AGENT_ID = "riordina-agent-001"
from .config import MERCHANT_URL as MERCHANT_BASE  # noqa: E402


class UntrustedMerchant(Exception):
    pass


def registry_entry(merchant_id: str) -> dict:
    if merchant_id not in REGISTRY or merchant_id.startswith("_"):
        raise UntrustedMerchant(f"merchant '{merchant_id}' non presente nel registro verificato")
    return REGISTRY[merchant_id]


def _verify(merchant_id: str, envelope: dict) -> dict:
    entry = registry_entry(merchant_id)
    if envelope.get("merchant_id") != merchant_id:
        raise UntrustedMerchant("merchant_id nella risposta non corrisponde")
    pub = serialization.load_pem_public_key((ROOT / entry["public_key_file"]).read_bytes())
    canonical = json.dumps(envelope["payload"], sort_keys=True, separators=(",", ":")).encode()
    try:
        pub.verify(base64.b64decode(envelope["signature"]), canonical)
    except (InvalidSignature, KeyError, ValueError) as e:
        raise UntrustedMerchant("firma del merchant NON valida") from e
    return envelope["payload"]


def _url(merchant_id: str, path: str) -> str:
    return f"{registry_entry(merchant_id)['endpoint']}/m/{merchant_id}{path}"


def get_quote(merchant_id: str, sku: str) -> dict:
    r = httpx.get(_url(merchant_id, f"/products/{sku}"), timeout=10)
    r.raise_for_status()
    return _verify(merchant_id, r.json())


KYM_EXT = "com.github.jacopobellosi.kym"
ACP_HEADERS = {"API-Version": "2026-04-17"}


def create_checkout(merchant_id: str, sku: str, quantity: int, mandate_id: str) -> dict:
    # ACP: Idempotency-Key obbligatoria sui POST; l'agente dichiara le estensioni che capisce.
    headers = {**ACP_HEADERS, "Idempotency-Key": str(uuid.uuid4())}
    r = httpx.post(_url(merchant_id, "/checkout_sessions"), timeout=10, headers=headers,
                   json={"sku": sku, "quantity": quantity, "buyer_agent_id": AGENT_ID,
                         "mandate_id": mandate_id, "capabilities": {"extensions": [KYM_EXT]}})
    r.raise_for_status()
    return _verify(merchant_id, r.json())


def kym_extension_active(session: dict) -> bool:
    """Il negozio ha attivato l'estensione KYM per questa sessione (capabilities.extensions)?"""
    exts = (session.get("capabilities") or {}).get("extensions", [])
    return any(e.get("name") == KYM_EXT for e in exts if isinstance(e, dict))


def complete_checkout(merchant_id: str, session_id: str, payment_reference: str) -> dict:
    r = httpx.post(_url(merchant_id, f"/checkout_sessions/{session_id}/complete"), timeout=10,
                   headers={**ACP_HEADERS, "Idempotency-Key": str(uuid.uuid4())}, json={"payment_reference": payment_reference})
    r.raise_for_status()
    return _verify(merchant_id, r.json())
