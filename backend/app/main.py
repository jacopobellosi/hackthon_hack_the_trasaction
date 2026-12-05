"""API + dashboard. Avvio: uvicorn backend.app.main:app --reload --port 8000"""
from __future__ import annotations

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from fastapi import HTTPException

from . import audit, evidence, guardian, history, kym, obp, orchestrator, registry
from .config import MANDATE, MERCHANT_URL, OBP_MODE, ROOT, ANTHROPIC_API_KEY

app = FastAPI(title="Riordina — agente di acquisto con mandato")


class ChatIn(BaseModel):
    chat_id: str = "demo"
    text: str
    channel: str = "web"


@app.post("/api/chat")
def chat(m: ChatIn):
    return {"replies": orchestrator.handle(m.chat_id, m.text, m.channel)}


@app.get("/api/audit")
def get_audit(since: int = 0):
    return {"events": audit.events(since), "integrity": audit.verify()}


@app.get("/api/state")
def state(consume_outbox: bool = False):
    return {
        "mandate": MANDATE,
        "recurring": history.recurring_summary(),
        "orders": orchestrator.orders,
        "month_spent": orchestrator._month_spent(),
        "outbox": orchestrator.pop_outbox("demo") if consume_outbox else [],
        "bank_app": [{"chat_id": k, **v} for k, v in obp.pending_otps.items()],
        "modes": {"obp": OBP_MODE, "llm": "claude" if ANTHROPIC_API_KEY else "euristico"},
    }


class ScenarioIn(BaseModel):
    scenario: str


@app.post("/api/scenario")
def scenario(s: ScenarioIn):
    r = httpx.post(f"{MERCHANT_URL}/admin/scenario", json={"scenario": s.scenario}, timeout=5)
    return r.json()


# --- API per agenti esterni (usata anche dal server MCP) -------------------------------

class AuthorizeIn(BaseModel):
    agent_id: str
    merchant_id: str
    sku: str
    quantity: int = 1
    user_request: str = ""
    user_id: str = "demo"


@app.post("/api/v1/authorize")
def authorize(a: AuthorizeIn):
    """Qualunque agente deve passare di qui prima di pagare."""
    return orchestrator.external_request(a.user_id, a.agent_id, a.merchant_id, a.sku, a.quantity,
                                         a.user_request)


@app.get("/api/v1/mandate")
def mandate():
    return MANDATE


# --- Prova di autorizzazione e contestazioni ----------------------------------------

def _order(order_id: str) -> dict:
    o = next((o for o in orchestrator.orders if o["order_id"] == order_id), None)
    if not o:
        raise HTTPException(404, "ordine non trovato")
    return o


@app.get("/api/orders/{order_id}/proof")
def proof(order_id: str):
    return evidence.build(_order(order_id))


class ProofIn(BaseModel):
    payload: dict
    signature: str
    public_key: str = ""


@app.post("/api/proof/verify")
def verify_proof(p: ProofIn):
    return {"valid": evidence.verify(p.model_dump())}


class DisputeIn(BaseModel):
    order_id: str
    reason: str = "Non ho autorizzato questo acquisto"


@app.post("/api/disputes")
def dispute(d: DisputeIn):
    return evidence.resolve_dispute(_order(d.order_id), d.reason)


@app.post("/api/demo/tamper")
def tamper():
    """SOLO DEMO: altera un evento di consenso per mostrare che la catena lo rileva."""
    target = next((e["seq"] for e in reversed(audit.events()) if e["event"] == "order_authorised"), 0)
    return audit.tamper_demo(target)


# --- Guardiano dei bonifici: autorizzato non vuol dire voluto ---------------------------

class TransferIn(BaseModel):
    iban: str
    name: str
    amount: float
    reference: str = ""
    context: str = ""          # messaggio/email/chiamata che ha portato al bonifico
    initiated_by: str = "human"


@app.post("/api/transfers")
def new_transfer(t: TransferIn):
    return guardian.submit(t.model_dump())


@app.get("/api/transfers")
def transfers():
    return {"transfers": guardian.list_all(), "trusted_contact": guardian.PAYEES["trusted_contact"]}


class ConfirmIn(BaseModel):
    acknowledged_warning: bool = False
    skip_wait_demo: bool = False


@app.post("/api/transfers/{tid}/confirm")
def confirm_transfer(tid: str, c: ConfirmIn):
    return guardian.confirm(tid, c.acknowledged_warning, c.skip_wait_demo)


@app.post("/api/transfers/{tid}/cancel")
def cancel_transfer(tid: str):
    return guardian.cancel(tid)


@app.post("/api/transfers/{tid}/dispute")
def dispute_transfer(tid: str):
    return guardian.dispute(tid)


# --- KYM: Know Your Merchant ------------------------------------------------------------

@app.get("/api/kym/{merchant_id}")
def kym_verify(merchant_id: str, attest: bool = False):
    r = kym.verify_merchant(merchant_id)
    orchestrator.last_kym.clear(); orchestrator.last_kym.update(r)
    return kym.attestation(r) if attest else r


@app.get("/api/kym-last")
def kym_last():
    return {**orchestrator.last_kym, "checkout": orchestrator.last_checkout or None}


# --- Registro aperto (API pubblica in lettura) -------------------------------------------

@app.get("/api/registry")
def registry_all():
    return registry.snapshot()


@app.get("/api/registry/merchants/{merchant_id}")
def registry_merchant(merchant_id: str):
    return registry.merchant_score(merchant_id)


@app.get("/api/registry/iban/{iban}")
def registry_iban(iban: str):
    return registry.iban_reputation(iban)


@app.post("/api/reset")
def reset():
    orchestrator.orders.clear()
    orchestrator.conversations.clear()
    obp.pending_otps.clear()
    audit.clear_demo()
    guardian.pending.clear()
    guardian.executed.clear()
    registry.reload_demo()
    orchestrator.last_kym.clear()
    orchestrator.last_checkout.clear()
    return {"ok": True}


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "dashboard" / "index.html")


@app.get("/kym.css")
def dashboard_css():
    # CSS generato in locale con Tailwind: la demo funziona anche senza internet.
    return FileResponse(ROOT / "dashboard" / "kym.css", media_type="text/css")
