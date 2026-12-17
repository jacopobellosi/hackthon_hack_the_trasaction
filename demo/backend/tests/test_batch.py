"""Batch CLI: input parsing and CSV output, with a fake scan (no network)."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from app import batch


def fake_summary(domain: str, score: int, grade: str) -> dict[str, Any]:
    return {
        "domain": domain, "score": score, "grade": grade, "coverage": 0.8,
        "caps_applied": [{"check_id": "hidden_injection", "cap": 20, "reason": "x"}],
        "cached_at": None,
        "results": [
            {"id": "hidden_injection", "status": "fail", "score": 0, "basis": "observed",
             "summary": "The page hides instructions aimed at AI agents."},
            {"id": "price_anomaly", "status": "warn", "score": 50, "basis": "inferred",
             "summary": "Prices 60% below market."},
            {"id": "urlhaus", "status": "skipped", "score": None, "basis": "missing",
             "summary": "No key."},
        ],
    }


def test_read_targets(tmp_path: Path) -> None:
    f = tmp_path / "in.txt"
    f.write_text("# comment\n\nshop.example.it, fraud\nhttps://ok.example.it/\n", "utf-8")
    assert batch.read_targets(f) == [("shop.example.it", "fraud"), ("https://ok.example.it/", "")]


async def test_batch_writes_csv_and_json(tmp_path: Path, monkeypatch) -> None:
    async def fake_scan(target: str, label: str, *, fresh: bool) -> batch.Row:
        if target == "down.example.it":
            return batch.Row(target, label, error="does not resolve")
        return batch.Row(target, label, summary=fake_summary(target, 20, "risky"), seconds=3.2)

    monkeypatch.setattr(batch, "scan_one", fake_scan)
    rows = await batch.run_batch([("shop.example.it", "fraud"), ("down.example.it", "")],
                                 concurrency=2, fresh=False)
    out = tmp_path / "report.csv"
    batch.write_outputs(rows, out)

    with out.open(encoding="utf-8-sig") as f:
        records = list(csv.DictReader(f))
    first, second = records
    assert first["analyst_label"] == "fraud" and first["verdict"] == "do_not_pay"
    assert first["score"] == "20" and "Hidden instructions" in first["score_capped_by"]
    assert first["top_findings"].startswith("Hidden instructions for AI agents:")
    assert (first["checks_observed"], first["checks_inferred"], first["checks_missing"]) == (
        "1", "1", "1")
    assert first["hidden_injection"] == "fail 0"
    assert second["verdict"] == "scan_error"
    assert out.with_suffix(".json").exists()
