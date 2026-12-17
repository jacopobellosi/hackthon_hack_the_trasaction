"""Batch scan: score a list of merchants and write a CSV an analyst can open in Excel.

    uv run python -m app.batch merchants.txt -o report.csv
    uv run python -m app.batch merchants.txt -o report.csv --concurrency 2 --fresh

Input: one URL or domain per line. An optional second column (comma-separated) is the
analyst's label for that merchant, e.g. ``legit`` or ``fraud``; it is copied to the CSV so
KYM's verdict can be compared with a manual review. Lines starting with # are ignored.

Output: the CSV (one row per merchant: score, verdict, top findings, how much of the result
is observed / inferred / missing, one column per check) and a JSON file next to it with
every full report. Scans go through the on-disk cache, so re-running the batch is free and
instant; ``--fresh`` forces new scans.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import csv
import json
import logging
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.agent import VERDICTS
from app.config import get_settings
from app.core import cache as scan_cache
from app.core import registry
from app.core.runner import run_scan

log = logging.getLogger("app.batch")

TOP_FINDINGS = 3
# Cached scans are replayed without the pauses that make them look live in the UI.
SETTINGS = get_settings().model_copy(update={"cache_replay_delay_s": 0.0})


@dataclass
class Row:
    target: str
    label: str = ""
    summary: dict[str, Any] | None = None
    error: str | None = None
    seconds: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)


def read_targets(path: Path) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        target, _, label = line.partition(",")
        out.append((target.strip(), label.strip()))
    return out


async def scan_one(target: str, label: str, *, fresh: bool) -> Row:
    row = Row(target=target, label=label)
    started = time.perf_counter()
    async with contextlib.aclosing(
        run_scan(target, settings=SETTINGS, cache=scan_cache.default_cache(), fresh=fresh)
    ) as stream:
        async for name, payload in stream:
            if name == "scan.completed":
                row.summary = payload
            elif name == "scan.error":
                row.error = payload["message"]
    row.seconds = time.perf_counter() - started
    return row


def findings(summary: dict[str, Any], names: dict[str, str]) -> str:
    bad = [r for r in summary["results"] if r["status"] in ("fail", "warn")]
    bad.sort(key=lambda r: (r["status"] != "fail", r.get("score") if r.get("score") is not None
                            else 100))
    return " | ".join(f"{names.get(r['id'], r['id'])}: {r['summary']}" for r in bad[:TOP_FINDINGS])


def to_csv_row(row: Row, check_ids: list[str], names: dict[str, str]) -> dict[str, Any]:
    base: dict[str, Any] = {"merchant": row.target, "analyst_label": row.label}
    s = row.summary
    if s is None:
        return base | {"verdict": "scan_error", "top_findings": row.error or "no result",
                       "scan_seconds": round(row.seconds, 1)}
    basis = Counter(r.get("basis") for r in s["results"])
    base |= {
        "domain": s["domain"],
        "score": s["score"] if s["score"] is not None else "",
        "grade": s["grade"],
        "verdict": VERDICTS.get(s["grade"], ("",))[0],
        "score_capped_by": "; ".join(f"{names.get(c['check_id'], c['check_id'])} ({c['cap']})"
                                     for c in s.get("caps_applied", [])),
        "top_findings": findings(s, names),
        "coverage_pct": round(100 * s.get("coverage", 0)),
        "checks_observed": basis.get("observed", 0),
        "checks_inferred": basis.get("inferred", 0),
        "checks_simulated": basis.get("simulated", 0),
        "checks_missing": basis.get("missing", 0),
        "scan_seconds": round(row.seconds, 1),
        "from_cache": s.get("cached_at") or "",
    }
    by_id = {r["id"]: r for r in s["results"]}
    for cid in check_ids:
        r = by_id.get(cid)
        if r is None:
            base[cid] = ""
        else:
            base[cid] = f"{r['status']} {r['score']}" if r.get("score") is not None else r["status"]
    return base


async def run_batch(targets: list[tuple[str, str]], *, concurrency: int, fresh: bool) -> list[Row]:
    sem = asyncio.Semaphore(max(1, concurrency))
    done = 0

    async def one(target: str, label: str) -> Row:
        nonlocal done
        async with sem:
            row = await scan_one(target, label, fresh=fresh)
        done += 1
        score = row.summary["score"] if row.summary else "-"
        grade = row.summary["grade"] if row.summary else row.error
        print(f"[{done}/{len(targets)}] {target}: {score} {grade} ({row.seconds:.0f}s)",
              file=sys.stderr)
        return row

    return list(await asyncio.gather(*(one(t, lab) for t, lab in targets)))


def write_outputs(rows: list[Row], out: Path) -> None:
    metas = [c.meta for c in registry.load_checks()]
    check_ids = [m.id for m in metas]
    names = {m.id: m.name for m in metas}
    records = [to_csv_row(r, check_ids, names) for r in rows]
    columns = [
        "merchant", "analyst_label", "domain", "score", "grade", "verdict", "score_capped_by",
        "top_findings", "coverage_pct", "checks_observed", "checks_inferred", "checks_simulated",
        "checks_missing", "scan_seconds", "from_cache", *check_ids,
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so Excel shows accents correctly.
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(records)
    full = [{"merchant": r.target, "analyst_label": r.label, "error": r.error,
             "report": r.summary} for r in rows]
    out.with_suffix(".json").write_text(json.dumps(full, ensure_ascii=False, indent=2),
                                        encoding="utf-8")


def print_overview(rows: list[Row]) -> None:
    ok = [r for r in rows if r.summary]
    grades = Counter(r.summary["grade"] for r in ok if r.summary)
    secs = sorted(r.seconds for r in ok)
    print(f"\n{len(ok)}/{len(rows)} merchants scanned: " +
          ", ".join(f"{g} {n}" for g, n in grades.most_common()), file=sys.stderr)
    if secs:
        print(f"median scan time {secs[len(secs) // 2]:.0f}s", file=sys.stderr)
    labelled = [r for r in ok if r.label and r.summary]
    if labelled:
        table = Counter((r.label, r.summary["grade"]) for r in labelled if r.summary)
        print("analyst label x KYM grade:", file=sys.stderr)
        for (label, grade), n in sorted(table.items()):
            print(f"  {label:>12} -> {grade:<8} {n}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Scan a list of merchants and write a CSV report.")
    p.add_argument("input", type=Path, help="text file, one URL or domain per line [,label]")
    p.add_argument("-o", "--output", type=Path, default=Path("kym-batch.csv"))
    p.add_argument("--concurrency", type=int, default=2,
                   help="merchants scanned at once (free LLM tiers: keep it low)")
    p.add_argument("--fresh", action="store_true", help="ignore cached scans")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    targets = read_targets(args.input)
    if not targets:
        print("No merchants in the input file.", file=sys.stderr)
        return 1
    rows = asyncio.run(run_batch(targets, concurrency=args.concurrency, fresh=args.fresh))
    write_outputs(rows, args.output)
    print_overview(rows)
    print(f"\nCSV: {args.output}\nJSON: {args.output.with_suffix('.json')}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
