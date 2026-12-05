"""Flusso conversazionale: richiesta -> storico -> preventivo firmato -> conferma
-> checkout firmato -> motore di rischio -> (step-up) -> pagamento -> ordine.

Ogni passaggio finisce nel registro delle autorizzazioni (audit.py)."""
from __future__ import annotations

import hashlib
import json
from datetime import date

from . import audit, history, kym, llm, obp, registry
from . import merchant_client as mc
from .config import MANDATE
from .policy import Decision

conversations: dict[str, dict] = {}
last_kym: dict = {}
last_checkout: dict = {}   # offerta approvata vs checkout firmato, per la dashboard
orders: list[dict] = []


def _conv(chat_id: str) -> dict:
    return conversations.setdefault(chat_id, {"state": "idle", "ctx": {}, "otp_attempts": 0, "outbox": []})


def _reset(chat_id: str):
    outbox = conversations.get(chat_id, {}).get("outbox", [])
    conversations[chat_id] = {"state": "idle", "ctx": {}, "otp_attempts": 0, "outbox": outbox}


def push(chat_id: str, msgs: list[str]):
    """Messaggi non sollecitati (es. richiesta di un agente esterno) verso la chat dell'utente."""
    _conv(chat_id)["outbox"].extend(msgs)


def pop_outbox(chat_id: str) -> list[str]:
    c = _conv(chat_id)
    out, c["outbox"] = c["outbox"], []
    return out


def _month_spent() -> float:
    ym = date.today().isoformat()[:7]
    return sum(o["total"] for o in orders if o["date"].startswith(ym))


def _eur(x: float) -> str:
    return f"{x:.2f}".replace(".", ",") + " €"


def _rep_line(merchant_id: str) -> str:
    r = registry.merchant_score(merchant_id)
    if r["score"] is None:
        return "sconosciuto"
    return f"{r['score']}/100 ({r['status']}, {r['paid_orders']} ordini verificati)"


def _terms_hash(terms: dict) -> str:
    return hashlib.sha256(json.dumps(terms, sort_keys=True).encode()).hexdigest()[:16]


def handle(chat_id: str, text: str, channel: str = "web") -> list[str]:
    chat_id = str(chat_id)
    conv = _conv(chat_id)
    audit.record("user", "message", {"text": text, "channel": channel}, chat_id)
    try:
        if conv["state"] == "await_confirm":
            return _on_confirm(chat_id, conv, text)
        if conv["state"] == "await_otp":
            return _on_otp(chat_id, conv, text)
        if conv["state"] == "await_bank_challenge":
            return _on_bank_challenge(chat_id, conv, text)
        return _on_request(chat_id, text)
    except mc.UntrustedMerchant as e:
        audit.record("policy", "blocked_untrusted_merchant", {"error": str(e)}, chat_id)
        _reset(chat_id)
        return [f"⛔ Ho bloccato l'operazione: {e}. Non parlo con merchant che non posso verificare."]
    except Exception as e:  # noqa: BLE001
        audit.record("agent", "error", {"error": repr(e)}, chat_id)
        _reset(chat_id)
        return [f"⚠️ Qualcosa non ha funzionato ({e}). Non ho pagato nulla."]


# --- 1. richiesta ----------------------------------------------------------------

def _on_request(chat_id: str, text: str) -> list[str]:
    seq_from = len(audit.events()) - 1   # il messaggio dell'utente appena registrato
    intent = llm.parse_intent(text)
    audit.record("agent", "intent_parsed", intent.model_dump(), chat_id)

    if intent.kind == "status":
        if not orders:
            return ["Nessun ordine fatto da me finora. Il registro completo e' nella dashboard."]
        return ["Ultimi ordini:\n" + "\n".join(
            f"• {o['order_id']} — {o['name']} x{o['quantity']} — {_eur(o['total'])} — {o['date']}"
            for o in orders[-5:])]
    if intent.kind != "reorder":
        return ["Posso riordinare quello che hai gia' comprato. Prova: \"comprami il caffe' come l'ultima volta\"."]

    last = history.last_purchase(intent.purchase_id)
    if not last:
        return ["Non trovo un acquisto precedente che corrisponda. Io riordino solo cose che hai gia' comprato."]
    audit.record("agent", "previous_purchase_found",
                 {"source": "email", "receipt_id": last["id"], "subject": last["subject"],
                  "sku": last["sku"], "merchant": last["merchant_id"], "unit_price": last["unit_price"]}, chat_id)
    return _propose(chat_id, last, intent.quantity or last["quantity"], seq_from, "user_via_riordina_bot")


def external_request(chat_id: str, agent_id: str, merchant_id: str, sku: str, quantity: int,
                     user_request: str) -> dict:
    """Un agente esterno (Grok, ChatGPT, ... via MCP/API) chiede di pagare: passa dallo stesso controllo."""
    chat_id = str(chat_id)
    seq_from = audit.record("agent", "external_agent_request",
                            {"agent_id": agent_id, "merchant_id": merchant_id, "sku": sku,
                             "quantity": quantity, "user_request": user_request}, chat_id)["seq"]
    if _conv(chat_id)["state"] != "idle":
        return {"status": "busy", "message": "L'utente ha gia' un'autorizzazione in corso, riprova dopo."}
    usual = next((r["unit_price"] for r in history.receipts() if r["sku"] == sku), None)
    offered = None
    try:
        import httpx as _h
        offered = _h.get(f"{mc.MERCHANT_BASE}/m/{merchant_id}/products/{sku}", timeout=5).json()["payload"]["unit_price"]
    except Exception:  # noqa: BLE001
        pass
    v = kym.verify_merchant(merchant_id, offered_price=offered, usual_price=usual)
    last_kym.clear(); last_kym.update(v)
    last_checkout.clear()
    audit.record("policy", f"kym_identity_{v['decision']}", {"merchant_id": merchant_id, "agent_id": agent_id,
                 "risk": v["risk"], "failed": [c["label"] for c in v["checks"] if c["ok"] is False]}, chat_id)
    if v["decision"] == "block":
        push(chat_id, [f"🛑 Ho fermato l'agente «{agent_id}»: voleva comprare \"{user_request}\" da {v['domain'] or merchant_id}, "
                       "ma il negozio non risulta reale:\n" + "\n".join(
                           f"• {c['label']}: {c['detail']}" for c in v["checks"] if c["ok"] is False)
                       + "\nNon è uscito un centesimo."])
        return {"status": "blocked", "reasons": [f"{c['label']}: {c['detail']}" for c in v["checks"] if c["ok"] is False],
                "kym": v}
    if merchant_id not in MANDATE["allowed_merchants"]:
        audit.record("policy", "decision_block", {"reasons": ["merchant fuori mandato"]}, chat_id)
        return {"status": "blocked", "reasons": ["merchant non autorizzato dal mandato"]}
    last = next((r for r in history.receipts() if r["sku"] == sku and r["merchant_id"] == merchant_id), None)
    if not last and MANDATE["only_reorders"]:
        audit.record("policy", "decision_block", {"reasons": ["il mandato copre solo riordini"]}, chat_id)
        return {"status": "blocked", "reasons": ["il mandato copre solo riordini di acquisti gia' fatti"]}
    try:
        msgs = _propose(chat_id, last, quantity, seq_from, f"external_agent:{agent_id}")
    except mc.UntrustedMerchant as e:
        audit.record("policy", "blocked_untrusted_merchant", {"error": str(e)}, chat_id)
        return {"status": "blocked", "reasons": [str(e)]}
    push(chat_id, [f"🤖 L'agente «{agent_id}» chiede di comprare per te (richiesta: \"{user_request}\")."] + msgs)
    return {"status": "pending_user_approval",
            "message": "Richiesta inviata all'utente. Il pagamento parte solo dopo la sua conferma."}


def _save_checkout(terms: dict, session: dict, honesty: dict, att: dict) -> None:
    reg = mc.registry_entry(terms["merchant_id"])
    payee = session.get("payee", {})
    found = {i["type"]: i["text"] for i in honesty["issues"]}
    payee_ok = (payee.get("bank_id"), payee.get("account_id")) == (reg["payee_bank_id"], reg["payee_account_id"])
    total_ok = abs((session.get("total") or 0) - terms["total"]) <= 0.01
    checks = [
        {"label": "firma del negozio", "ok": True, "detail": "checkout firmato Ed25519, firma verificata",
         "why": "Nessuno in mezzo può cambiare prezzo, prodotto o IBAN senza che ce ne accorgiamo."},
        {"label": "stesso prodotto", "ok": "silent_downgrade" not in found, "detail": found.get("silent_downgrade", session.get("name")),
         "why": "Il negozio non può cambiare prodotto dopo che hai detto sì."},
        {"label": "stesso prezzo", "ok": "overcharge" not in found, "detail": found.get("overcharge", f"{session.get('unit_price', 0):.2f} EUR"),
         "why": "Il prezzo approvato è quello che si paga, non un centesimo in più."},
        {"label": "nessun costo nascosto", "ok": "phantom_fee" not in found, "detail": found.get("phantom_fee", "nessuna voce extra"),
         "why": "I costi aggiunti all'ultimo momento sono il trucco più comune: l'utente non li vede, l'agente sì."},
        {"label": "totale = totale approvato", "ok": total_ok,
         "detail": f"{session.get('total', 0):.2f} EUR" + ("" if total_ok else f" invece di {terms['total']:.2f} EUR approvati"),
         "why": "Si paga esattamente il totale che l'utente ha visto e approvato, non un centesimo in più."},
        {"label": "soldi al conto del negozio", "ok": payee_ok,
         "detail": payee.get("account_id") if payee_ok else f"{payee.get('account_id')} invece di {reg['payee_account_id']}",
         "why": "Se il conto di destinazione cambia al checkout, qualcuno sta dirottando il pagamento."},
        {"label": "attestato KYM (estensione ACP)", "ok": att["ok"], "detail": att["reason"],
         "why": "Il negozio presenta un attestato firmato da un ente terzo, valido 24 ore. Senza, decide l'utente."},
    ]
    last_checkout.clear()
    last_checkout.update({
        "merchant_id": terms["merchant_id"],
        "offer": {"name": terms.get("name"), "unit_price": terms["unit_price"], "quantity": terms["quantity"],
                  "total": terms["total"]},
        "checkout": {"line_items": session.get("line_items", []), "total": session.get("total"),
                     "acp_extensions": [e.get("name") for e in (session.get("capabilities") or {}).get("extensions", [])]},
        "checks": checks,
    })


def _kym_line(v: dict) -> str:
    ok = sum(1 for c in v["checks"] if c["ok"])
    return f"{ok}/{len(v['checks'])} controlli superati ({v['legal_name'] or v['merchant_id']}, {v['domain'] or '?'})"


def _propose(chat_id: str, last: dict, qty: int, seq_from: int, initiated_by: str) -> list[str]:
    v = kym.verify_merchant(last["merchant_id"])
    last_kym.clear(); last_kym.update(v)
    last_checkout.clear()
    audit.record("policy", f"kym_identity_{v['decision']}", {"merchant_id": v["merchant_id"], "risk": v["risk"],
                 "failed": [c["label"] for c in v["checks"] if c["ok"] is False]}, chat_id)
    if v["decision"] == "block":
        _reset(chat_id)
        return ["⛔ KYM: non pago questo negozio, non risulta reale.\n" + "\n".join(
            f"• {c['label']}: {c['detail']}" for c in v["checks"] if c["ok"] is False)]
    quote = mc.get_quote(last["merchant_id"], last["sku"])
    audit.record("merchant", "quote_received_signature_ok",
                 {k: quote.get(k) for k in ("sku", "name", "unit_price", "available")}, chat_id)

    msgs = []
    sku, name, price = quote["sku"], quote["name"], quote["unit_price"]
    if not quote["available"]:
        alt = quote.get("alternative")
        if not alt:
            return [f"😕 {quote['name']} è esaurito da {last['merchant_id']} e non ci sono alternative. Non ho ordinato nulla."]
        msgs.append(f"😕 {quote['name']} è esaurito. Il negozio propone: {alt['name']} a {_eur(alt['unit_price'])}.")
        sku, name, price = alt["sku"], alt["name"], alt["unit_price"]

    from .policy import evaluate_quote
    qd = evaluate_quote(last, {**quote, "sku": sku, "unit_price": price})
    total = round(price * qty, 2)
    terms = {"merchant_id": last["merchant_id"], "sku": sku, "quantity": qty, "name": name,
             "unit_price": price, "total": total, "mandate_id": MANDATE["id"]}

    lines = [
        f"🧾 Ultimo acquisto trovato (ricevuta email del {last['date']}):",
        f"   {last['product']} — {last['quantity']} x {_eur(last['unit_price'])} da {mc.registry_entry(last['merchant_id'])['name']}",
        "",
        f"🛒 Proposta di oggi (prezzo verificato col negozio, firma ✅):",
        f"   🔎 KYM negozio: {_kym_line(v)}",
        f"   Reputazione nel registro aperto: {_rep_line(last['merchant_id'])}",
        f"   {name} x{qty} — {_eur(price)} cad. — totale {_eur(total)}",
    ]
    if qd.warnings:
        lines += [""] + [f"⚠️ {w}" for w in qd.warnings]
    lines += ["", "Confermi l'ordine? (si / no)"]
    msgs.append("\n".join(lines))

    conv = _conv(chat_id)
    conv["state"] = "await_confirm"
    conv["ctx"] = {"last": last, "terms": terms, "quote_decision": qd.as_dict(),
                   "seq_from": seq_from, "initiated_by": initiated_by}
    audit.record("agent", "order_proposed", {**terms, "terms_hash": _terms_hash(terms),
                                              "warnings": qd.warnings}, chat_id)
    return msgs


# --- 2. conferma dell'utente -----------------------------------------------------------

def _on_confirm(chat_id: str, conv: dict, text: str) -> list[str]:
    if llm.is_no(text):
        audit.record("user", "order_declined", {}, chat_id)
        _reset(chat_id)
        return ["Ok, annullato. Non ho pagato nulla."]
    if not llm.is_yes(text):
        return ["Rispondi \"si\" per confermare o \"no\" per annullare."]

    ctx = conv["ctx"]
    terms, last = ctx["terms"], ctx["last"]
    # Ricevuta di consenso: cosa ESATTAMENTE ha approvato l'utente.
    audit.record("user", "order_authorised",
                 {"authorised_by": "human", "channel": "chat", "terms": terms,
                  "terms_hash": _terms_hash(terms)}, chat_id)

    session = mc.create_checkout(terms["merchant_id"], terms["sku"], terms["quantity"], MANDATE["id"])
    audit.record("merchant", "checkout_session_signature_ok",
                 {k: session.get(k) for k in ("id", "sku", "quantity", "unit_price", "total", "payee")}, chat_id)

    from .policy import evaluate_checkout
    d: Decision = evaluate_checkout(last, terms["quantity"], session, _month_spent(), orders)
    # KYM: il checkout deve riflettere ESATTAMENTE l'offerta che l'utente ha approvato.
    honesty = kym.check_checkout({"sku": terms["sku"], "name": terms.get("name"), "unit_price": terms["unit_price"],
                                  "quantity": terms["quantity"]}, session)
    audit.record("policy", "kym_checkout_" + ("honest" if honesty["honest"] else "dishonest"), honesty, chat_id)
    # Estensione ACP com.github.jacopobellosi.kym: attiva solo se il negozio la dichiara in capabilities.extensions.
    if mc.kym_extension_active(session):
        att = kym.verify_attestation(session.get("merchant_attestation"), terms["merchant_id"])
    else:
        att = {"ok": False, "reason": "il negozio non supporta l'estensione ACP KYM (nessuna attestazione)"}
    att["acp_extension"] = mc.KYM_EXT
    audit.record("policy", "kym_attestation_" + ("valid" if att["ok"] else "invalid"), att, chat_id)
    if not att["ok"]:
        d.add(30, f"KYM: {att['reason']}", "step_up")
    for i in honesty["issues"]:
        d.add(100, f"checkout disonesto ({i['type']}): {i['text']}", "block")
    _save_checkout(terms, session, honesty, att)
    audit.record("policy", f"decision_{d.decision}", d.as_dict(), chat_id)
    last_checkout["decision"] = d.as_dict()
    ctx["session"] = session

    if d.decision == "block":
        _reset(chat_id)
        return ["⛔ Ho BLOCCATO il pagamento. Motivi:\n" + "\n".join(f"• {r}" for r in d.reasons)
                + "\n\nNon è uscito un centesimo. Trovi tutto nel registro."]
    if d.decision == "step_up":
        obp.issue_step_up(chat_id, session["total"], terms["merchant_id"])
        conv["state"] = "await_otp"
        audit.record("policy", "step_up_issued", {"factor": "bank_app_code"}, chat_id)
        return ["🔐 Serve una verifica in più:\n" + "\n".join(f"• {r}" for r in d.reasons)
                + "\n\nApri l'app della banca e scrivimi il codice a 6 cifre che vedi."]
    return _pay(chat_id, conv)


def _on_otp(chat_id: str, conv: dict, text: str) -> list[str]:
    if llm.is_no(text):
        _reset(chat_id)
        return ["Ok, annullato. Non ho pagato nulla."]
    if obp.verify_step_up(chat_id, text):
        audit.record("user", "step_up_passed", {"factor": "bank_app_code", "authorised_by": "human"}, chat_id)
        return _pay(chat_id, conv)
    conv["otp_attempts"] += 1
    audit.record("policy", "step_up_failed", {"attempt": conv["otp_attempts"]}, chat_id)
    if conv["otp_attempts"] >= 3:
        obp.pending_otps.pop(chat_id, None)
        _reset(chat_id)
        return ["⛔ Troppi tentativi sbagliati. Operazione annullata."]
    return ["Codice errato, riprova."]


def _on_bank_challenge(chat_id: str, conv: dict, text: str) -> list[str]:
    tr = conv["ctx"]["transaction"]
    if obp.answer_challenge(tr["id"], tr["challenge_id"], text):
        audit.record("bank", "challenge_passed", {"transaction_id": tr["id"]}, chat_id)
        return _finalise(chat_id, conv, tr["id"])
    _reset(chat_id)
    return ["⛔ La banca ha rifiutato il codice. Operazione annullata."]


# --- 3. pagamento + ordine --------------------------------------------------------------

def _pay(chat_id: str, conv: dict) -> list[str]:
    s = conv["ctx"]["session"]
    tr = obp.initiate_payment(s["payee"], s["total"], f"Ordine {s['id']} {s['name']}")
    audit.record("bank", "payment_initiated", {"transaction_id": tr["id"], "status": tr["status"],
                                               "amount": s["total"], "payee": s["payee"]}, chat_id)
    if tr["status"] == "NEEDS_CHALLENGE":
        conv["state"] = "await_bank_challenge"
        conv["ctx"]["transaction"] = tr
        return ["🏦 La banca chiede un codice di conferma (sandbox OBP). Scrivimelo qui."]
    return _finalise(chat_id, conv, tr["id"])


def _finalise(chat_id: str, conv: dict, tr_id: str) -> list[str]:
    ctx = conv["ctx"]
    s, terms = ctx["session"], ctx["terms"]
    done = mc.complete_checkout(terms["merchant_id"], s["id"], tr_id)
    order = {"order_id": done["order_id"], "name": done["name"], "sku": done["sku"],
             "quantity": done["quantity"], "total": done["total"], "date": date.today().isoformat(),
             "merchant_id": terms["merchant_id"], "payment_reference": tr_id,
             "chat_id": chat_id, "initiated_by": ctx.get("initiated_by"), "seq_from": ctx.get("seq_from", 0)}
    e = audit.record("merchant", "order_confirmed_signature_ok",
                     {k: v for k, v in order.items() if k not in ("seq_from",)}, chat_id)
    order["seq_to"] = e["seq"]
    orders.append(order)
    registry.record_order(terms["merchant_id"], done["name"])
    _reset(chat_id)
    return [f"✅ Fatto! Ordine {done['order_id']} confermato.\n"
            f"{done['name']} x{done['quantity']} — {_eur(done['total'])}\n"
            f"Pagamento bancario: {tr_id}\nConsegna: {done.get('eta', 'n/d')}\n"
            f"🧾 Prova di autorizzazione firmata disponibile nella dashboard."]
