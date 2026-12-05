"""Pagamenti tramite Open Bank Project sandbox (o mock locale).

Live: DirectLogin + transaction request SANDBOX_TAN + challenge.
Endpoint da verificare sulla sandbox all'inizio: https://apisandbox-portal.openbankproject.com/
"""
from __future__ import annotations

import random
import uuid

import httpx

from . import config as C

_token: str | None = None
pending_otps: dict[str, dict] = {}   # chat_id -> {otp, amount, merchant}  (mostrato nella "app banca" della dashboard)


def _base() -> str:
    return f"{C.OBP_BASE_URL}/obp/{C.OBP_API_VERSION}"


def _login() -> str:
    global _token
    if _token:
        return _token
    r = httpx.post(f"{C.OBP_BASE_URL}/my/logins/direct", timeout=20, headers={
        "Content-Type": "application/json",
        "DirectLogin": f'username="{C.OBP_USERNAME}",password="{C.OBP_PASSWORD}",consumer_key="{C.OBP_CONSUMER_KEY}"',
    })
    r.raise_for_status()
    _token = r.json()["token"]
    return _token


def _h() -> dict:
    return {"Authorization": f'DirectLogin token="{_login()}"', "Content-Type": "application/json"}


def transactions() -> list[dict]:
    if C.OBP_MODE != "live":
        return []
    r = httpx.get(f"{_base()}/banks/{C.OBP_BANK_ID}/accounts/{C.OBP_ACCOUNT_ID}/owner/transactions",
                  headers=_h(), timeout=20)
    r.raise_for_status()
    return r.json().get("transactions", [])


def initiate_payment(payee: dict, amount: float, description: str) -> dict:
    """Ritorna {id, status: COMPLETED|NEEDS_CHALLENGE, challenge_id?}."""
    if C.OBP_MODE == "live":
        body = {"to": {"bank_id": payee["bank_id"], "account_id": payee["account_id"]},
                "value": {"currency": "EUR", "amount": f"{amount:.2f}"},
                "description": description}
        r = httpx.post(f"{_base()}/banks/{C.OBP_BANK_ID}/accounts/{C.OBP_ACCOUNT_ID}/owner/"
                       f"transaction-request-types/SANDBOX_TAN/transaction-requests",
                       headers=_h(), json=body, timeout=30)
        r.raise_for_status()
        tr = r.json()
        challenge = tr.get("challenge") or (tr.get("challenges") or [None])[0]
        status = tr.get("status", "")
        if challenge and status != "COMPLETED":
            return {"id": tr.get("id"), "status": "NEEDS_CHALLENGE", "challenge_id": challenge.get("id")}
        return {"id": tr.get("id"), "status": "COMPLETED"}
    return {"id": "tr_" + uuid.uuid4().hex[:10], "status": "COMPLETED"}


# --- Step-up: secondo fattore FUORI dalla chat ---------------------------------
# Il codice compare nell'"app della banca" (pannello della dashboard), non su Telegram:
# chi controlla solo la chat (o un agente compromesso) non puo' approvare da solo.

def issue_step_up(chat_id: str, amount: float, merchant: str) -> str:
    otp = f"{random.randint(0, 999999):06d}"
    pending_otps[chat_id] = {"otp": otp, "amount": amount, "merchant": merchant}
    return otp


def verify_step_up(chat_id: str, answer: str) -> bool:
    p = pending_otps.get(chat_id)
    if p and p["otp"] == answer.strip():
        pending_otps.pop(chat_id)
        return True
    return False


def answer_challenge(tr_id: str, challenge_id: str, answer: str) -> bool:
    if C.OBP_MODE == "live":
        r = httpx.post(f"{_base()}/banks/{C.OBP_BANK_ID}/accounts/{C.OBP_ACCOUNT_ID}/owner/"
                       f"transaction-request-types/SANDBOX_TAN/transaction-requests/{tr_id}/challenge",
                       headers=_h(), json={"id": challenge_id, "answer": answer}, timeout=30)
        return r.status_code < 300 and r.json().get("status") == "COMPLETED"
    return True
