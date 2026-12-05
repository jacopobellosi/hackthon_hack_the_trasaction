"""Scoring formula (docs/ARCHITECTURE.md "Scoring")."""

from __future__ import annotations

import pytest

from app.core.models import Category, CheckMeta, CheckResult, Kind, Status
from app.core.scoring import compute_score, grade_for, weighted_average


def meta(id: str, weight: float = 1.0, category: Category = Category.DOMAIN) -> CheckMeta:
    return CheckMeta(id=id, name=id, description=id, category=category,
                     kind=Kind.DETERMINISTIC, weight=weight)


def res(id: str, score: int | None, cap: int | None = None, summary: str | None = None,
        status: Status = Status.PASS) -> CheckResult:
    return CheckResult(id=id, status=status, score=score, cap=cap,
                       summary=summary or f"{id} summary")


def na(id: str) -> CheckResult:
    return CheckResult(id=id, status=Status.SKIPPED, score=None, summary="n/a",
                       data={"not_applicable": True})


def test_weighted_average_and_skipped_results_left_out() -> None:
    metas = [meta("a", 2.0), meta("b", 1.0), meta("c", 5.0)]
    results = [res("a", 90), res("b", 60), na("c")]
    out = compute_score(results, metas)
    assert out.score == 76  # risk-weighted: the 60 counts more than in (180 + 60) / 3 = 80
    assert out.grade == "caution"
    assert out.caps_applied == []
    assert out.coverage == 1.0
    assert out.warnings == []


def test_round_half_up() -> None:
    assert weighted_average([(84, 1), (85, 1)]) == 85  # 84.5 -> 85 (not banker's 84)
    assert weighted_average([(0, 1), (1, 2)]) == 1  # 0.667 -> 1
    assert weighted_average([(0, 2), (1, 1)]) == 0  # 0.333 -> 0


def test_no_scores_gives_unknown() -> None:
    out = compute_score([res("a", None, status=Status.ERROR)], [meta("a")])
    assert out.score is None
    assert out.grade == "unknown"
    assert all(v is None for v in out.category_scores.values())
    assert set(out.category_scores) == set(Category)


def test_empty_scan() -> None:
    out = compute_score([], [])
    assert (out.score, out.grade, out.caps_applied) == (None, "unknown", [])


@pytest.mark.parametrize(
    ("score", "grade"),
    [(100, "trusted"), (80, "trusted"), (79, "caution"), (50, "caution"), (49, "risky"),
     (0, "risky"), (None, "unknown")],
)
def test_grade_boundaries(score: int | None, grade: str) -> None:
    assert grade_for(score) == grade


def test_caps_take_the_minimum_and_report_reason() -> None:
    metas = [meta("vat"), meta("typo"), meta("tls")]
    results = [
        res("vat", 10, cap=30, summary="VAT number is not valid in VIES"),
        res("typo", 0, cap=20, summary="Looks like a copy of amazon.it"),
        res("tls", 100),
    ]
    out = compute_score(results, metas)
    # risk-weighted average is already 11 (below every cap); caps are still reported
    assert out.score == 11
    assert out.grade == "risky"
    assert [(c.check_id, c.cap, c.reason) for c in out.caps_applied] == [
        ("typo", 20, "Looks like a copy of amazon.it"),
        ("vat", 30, "VAT number is not valid in VIES"),
    ]


def test_cap_above_score_does_not_raise_it() -> None:
    out = compute_score([res("a", 40, cap=90)], [meta("a")])
    assert out.score == 40
    assert out.caps_applied[0].cap == 90


def test_cap_without_score_on_same_check_still_caps() -> None:
    results = [res("a", 95), res("b", None, cap=10, status=Status.FAIL)]
    out = compute_score(results, [meta("a"), meta("b")])
    assert out.score == 10


def test_category_scores_are_uncapped_weighted_averages() -> None:
    metas = [
        meta("a", 1.0, Category.IDENTITY),
        meta("b", 3.0, Category.IDENTITY),
        meta("c", 1.0, Category.REPUTATION),
    ]
    results = [res("a", 100), res("b", 60), res("c", 0, cap=10)]
    out = compute_score(results, metas)
    assert out.category_scores[Category.IDENTITY] == 66  # risk-weighted
    assert out.category_scores[Category.REPUTATION] == 0
    assert out.category_scores[Category.DOMAIN] is None
    assert out.category_scores[Category.PAYMENTS] is None
    assert out.score == 10


def test_zero_weight_and_unknown_check() -> None:
    metas = [meta("a", 0.0), meta("b", 1.0)]
    # "a" has weight 0 -> ignored; "ghost" has no meta -> weight 1, no category
    out = compute_score([res("a", 0), res("b", 100), res("ghost", 50)], metas)
    assert out.score == 64  # risk-weighted: (100·1 + 50·2.5) / 3.5
    assert out.category_scores[Category.DOMAIN] == 100


def test_only_zero_weights_gives_unknown() -> None:
    out = compute_score([res("a", 70)], [meta("a", 0.0)])
    assert out.score is None and out.grade == "unknown"


# -- coverage -----------------------------------------------------------------------


def test_coverage_is_scored_weight_over_applicable_weight() -> None:
    metas = [meta("a", 2.0), meta("b", 1.0), meta("skip", 1.0), meta("err", 1.0), meta("na", 5.0)]
    results = [
        res("a", 90),
        res("b", 90),
        res("skip", None, status=Status.SKIPPED),  # missing key: counts against coverage
        res("err", None, status=Status.ERROR),
        na("na"),  # not applicable: excluded from the denominator
    ]
    out = compute_score(results, metas)
    assert out.coverage == 0.6  # 3 / 5
    assert out.grade == "trusted" and out.warnings == []


def test_low_coverage_lowers_trusted_to_caution_with_warning() -> None:
    metas = [meta("a", 3.0), meta("b", 5.0)]
    out = compute_score([res("a", 95), res("b", None, status=Status.SKIPPED)], metas)
    assert out.coverage == 0.375
    assert out.score == 95  # number unchanged
    assert out.grade == "caution"
    assert out.warnings == [
        "Only 38% of the checks could be completed, so KYM will not rate this shop as trusted."
    ]


def test_low_coverage_does_not_touch_other_grades() -> None:
    metas = [meta("a"), meta("b", 3.0)]
    out = compute_score([res("a", 60), res("b", None, status=Status.ERROR)], metas)
    assert (out.grade, out.coverage, out.warnings) == ("caution", 0.25, [])
    out = compute_score([res("a", 20), res("b", None, status=Status.ERROR)], metas)
    assert (out.grade, out.warnings) == ("risky", [])


def test_exactly_half_coverage_can_be_trusted() -> None:
    out = compute_score([res("a", 90), res("b", None, status=Status.SKIPPED)],
                        [meta("a"), meta("b")])
    assert out.coverage == 0.5 and out.grade == "trusted"


def test_coverage_zero_when_nothing_applicable() -> None:
    assert compute_score([na("a"), na("b")], [meta("a"), meta("b")]).coverage == 0.0
    assert compute_score([], []).coverage == 0.0


def test_scored_result_flagged_not_applicable_still_counts() -> None:
    r = CheckResult(id="a", status=Status.PASS, score=90, summary="x",
                    data={"not_applicable": True})
    assert compute_score([r], [meta("a")]).coverage == 1.0


def test_one_terrible_check_pulls_a_good_shop_out_of_trusted() -> None:
    """Team decision: a single horrible result must weigh more than its plain-average share."""
    metas = [meta(f"ok{i}", 1.5) for i in range(12)] + [meta("bad", 1.5)]
    results = [res(f"ok{i}", 100) for i in range(12)] + [res("bad", 10)]
    out = compute_score(results, metas)
    assert weighted_average((r.score, 1.5) for r in results) == 93  # plain average: trusted
    assert out.score == 70 and out.grade == "caution"


def test_mild_warnings_barely_move_the_score() -> None:
    metas = [meta(f"ok{i}", 1.5) for i in range(11)] + [meta("w1", 1.5), meta("w2", 1.5)]
    results = [res(f"ok{i}", 100) for i in range(11)] + [res("w1", 72), res("w2", 75)]
    out = compute_score(results, metas)
    assert out.score >= 93 and out.grade == "trusted"
