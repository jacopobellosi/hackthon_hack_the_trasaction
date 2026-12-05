"""Overall score, category scores, grade. OWNER: backend agent.

Formula is specified in docs/ARCHITECTURE.md ("Scoring"):

    eff_i   = weight_i · (1 + RISK_FACTOR · ((100 − score_i) / 100)²)   risk-weighted
    overall = round( Σ(score_i · eff_i) / Σ(eff_i) )   over checks with score != None
    overall = min(overall, min(cap_i))                 over checks with cap != None

A bad result gets up to (1 + RISK_FACTOR)× its weight, so one terrible check pulls
the score down much more than in a plain average while mild warnings barely move it.
    grade   = "trusted" if overall >= 80 else "caution" if overall >= 50 else "risky"

No score at all -> overall None, grade "unknown". Category scores are the same
risk-weighted average restricted to one category (caps are not applied to them).
Coverage uses the plain weights.
``round`` is half-up (84.5 -> 85), not Python's banker's rounding.

Coverage = Σ weight(checks with a score) / Σ weight(all checks except
not_applicable ones), 0.0 if the denominator is 0. Below MIN_COVERAGE a
"trusted" grade is lowered to "caution" (score unchanged) with a warning.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.core.models import CapApplied, Category, CheckMeta, CheckResult, Grade

TRUSTED_MIN = 80
CAUTION_MIN = 50
MIN_COVERAGE = 0.5


@dataclass
class ScoreBreakdown:
    score: int | None
    grade: Grade
    category_scores: dict[Category, int | None]
    caps_applied: list[CapApplied] = field(default_factory=list)
    coverage: float = 0.0
    warnings: list[str] = field(default_factory=list)


def _round_half_up(x: float) -> int:
    return math.floor(x + 0.5)


def grade_for(score: int | None) -> Grade:
    if score is None:
        return "unknown"
    if score >= TRUSTED_MIN:
        return "trusted"
    if score >= CAUTION_MIN:
        return "caution"
    return "risky"


def weighted_average(pairs: Iterable[tuple[int, float]]) -> int | None:
    """round(Σ s·w / Σ w) over (score, weight) pairs; None if there is nothing to average."""
    total = weights = 0.0
    for score, weight in pairs:
        if weight <= 0:
            continue
        total += score * weight
        weights += weight
    if weights == 0:
        return None
    return _round_half_up(total / weights)


RISK_FACTOR = 6.0


def risk_weight(score: int, weight: float) -> float:
    """weight × (1 + RISK_FACTOR·((100−score)/100)²): ×1 at 100, ×2.5 at 50, ×5.9 at 10."""
    gap = (100 - max(0, min(100, score))) / 100
    return weight * (1 + RISK_FACTOR * gap * gap)


def risk_weighted_average(pairs: Iterable[tuple[int, float]]) -> int | None:
    """weighted_average with each weight scaled by risk_weight (bad scores count more)."""
    return weighted_average((s, risk_weight(s, w)) for s, w in pairs if w > 0)


def compute_score(results: Sequence[CheckResult], metas: Sequence[CheckMeta]) -> ScoreBreakdown:
    """Score a scan. Results without a matching meta get weight 1 and no category."""
    by_id = {m.id: m for m in metas}
    scored = [r for r in results if r.score is not None]

    def weight(r: CheckResult) -> float:
        meta = by_id.get(r.id)
        return meta.weight if meta else 1.0

    overall = risk_weighted_average((r.score, weight(r)) for r in scored)  # type: ignore[misc]

    category_scores: dict[Category, int | None] = {
        cat: risk_weighted_average(
            (r.score, weight(r))  # type: ignore[misc]
            for r in scored
            if (m := by_id.get(r.id)) is not None and m.category == cat
        )
        for cat in Category
    }

    caps: list[CapApplied] = []
    if overall is not None:
        caps = sorted(
            (CapApplied(check_id=r.id, cap=r.cap, reason=r.summary)
             for r in results if r.cap is not None),
            key=lambda c: (c.cap, c.check_id),
        )
        if caps:
            overall = min(overall, caps[0].cap)

    # Coverage: a scored check always counts as applicable, even if (wrongly) flagged n/a.
    applicable = [r for r in results if r.score is not None or not is_not_applicable(r)]
    applicable_w = sum(max(weight(r), 0.0) for r in applicable)
    scored_w = sum(max(weight(r), 0.0) for r in scored)
    coverage = round(scored_w / applicable_w, 4) if applicable_w > 0 else 0.0

    grade = grade_for(overall)
    warnings: list[str] = []
    if grade == "trusted" and coverage < MIN_COVERAGE:
        grade = "caution"
        warnings.append(
            f"Only {_round_half_up(coverage * 100)}% of the checks could be completed, "
            "so KYM will not rate this shop as trusted."
        )

    return ScoreBreakdown(
        score=overall,
        grade=grade,
        category_scores=category_scores,
        caps_applied=caps,
        coverage=coverage,
        warnings=warnings,
    )


def is_not_applicable(result: CheckResult) -> bool:
    return result.data.get("not_applicable") is True
