"""Registro delle autorizzazioni append-only, a catena di hash.

Ogni evento contiene l'hash del precedente: se qualcuno modifica una riga,
verify() lo rileva. Risponde alla domanda "chi ha autorizzato cosa, e perche'".
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone

from .config import DATA

LOG_FILE = DATA / "audit_log.jsonl"
_lock = threading.Lock()
_events: list[dict] = []


def _hash(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def record(actor: str, event: str, data: dict | None = None, chat_id: str | None = None) -> dict:
    """actor: user | agent | merchant | policy | bank"""
    with _lock:
        entry = {
            "seq": len(_events),
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "actor": actor,
            "event": event,
            "chat_id": chat_id,
            "data": data or {},
            "prev_hash": _events[-1]["hash"] if _events else "0" * 64,
        }
        entry["hash"] = _hash(entry)
        _events.append(entry)
        with LOG_FILE.open("a") as f:
            f.write(json.dumps(entry, default=str) + "\n")
        return entry


def events(since: int = 0) -> list[dict]:
    return _events[since:]


def verify() -> dict:
    prev = "0" * 64
    for e in _events:
        if e["prev_hash"] != prev or _hash(e) != e["hash"]:
            return {"ok": False, "broken_at": e["seq"]}
        prev = e["hash"]
    return {"ok": True, "length": len(_events), "head": prev}


def tamper_demo(seq: int) -> dict:
    """SOLO DEMO: modifica un evento passato per mostrare che la catena se ne accorge."""
    with _lock:
        if 0 <= seq < len(_events):
            _events[seq]["data"] = {**_events[seq]["data"], "tampered": True}
    return verify()


def clear_demo():
    """SOLO DEMO: ricomincia la catena (bottone Reset)."""
    with _lock:
        _events.clear()
