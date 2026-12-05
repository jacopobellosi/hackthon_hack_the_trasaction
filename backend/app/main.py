"""API + dashboard. Avvio: uvicorn backend.app.main:app --reload --port 8000"""
from __future__ import annotations

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import audit, history, obp, orchestrator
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
def state():
    return {
        "mandate": MANDATE,
        "recurring": history.recurring_summary(),
        "orders": orchestrator.orders,
        "month_spent": orchestrator._month_spent(),
        "bank_app": [{"chat_id": k, **v} for k, v in obp.pending_otps.items()],
        "modes": {"obp": OBP_MODE, "llm": "claude" if ANTHROPIC_API_KEY else "euristico"},
    }


class ScenarioIn(BaseModel):
    scenario: str


@app.post("/api/scenario")
def scenario(s: ScenarioIn):
    r = httpx.post(f"{MERCHANT_URL}/admin/scenario", json={"scenario": s.scenario}, timeout=5)
    return r.json()


@app.post("/api/reset")
def reset():
    orchestrator.orders.clear()
    orchestrator.conversations.clear()
    obp.pending_otps.clear()
    return {"ok": True}


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "dashboard" / "index.html")
