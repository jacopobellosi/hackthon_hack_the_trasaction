// Same formula as the backend (docs/ARCHITECTURE.md § Scoring). Used for the
// live estimate while a scan is running and by the mock fixtures; the final
// numbers shown after scan.completed always come from the ScanSummary.
import type { CapApplied, Category, CheckMeta, CheckResult, Grade } from "./types"
import { CATEGORIES } from "./types"

// Risk-weighted: a check's weight grows the worse it scores, so one terrible
// result pulls the score down far more than in a plain average.
export const RISK_FACTOR = 6

export function riskWeight(score: number, weight: number): number {
  const gap = (100 - Math.max(0, Math.min(100, score))) / 100
  return weight * (1 + RISK_FACTOR * gap * gap)
}

export function weightedScore(results: CheckResult[], metas: Map<string, CheckMeta>): number | null {
  let num = 0
  let den = 0
  for (const r of results) {
    if (r.score == null) continue
    const base = metas.get(r.id)?.weight ?? 1
    if (base <= 0) continue
    const w = riskWeight(r.score, base)
    num += r.score * w
    den += w
  }
  return den > 0 ? Math.round(num / den) : null
}

export function capsOf(results: CheckResult[]): CapApplied[] {
  return results
    .filter((r) => r.cap != null)
    .map((r) => ({ check_id: r.id, cap: r.cap as number, reason: r.summary }))
}

export function overallScore(results: CheckResult[], metas: Map<string, CheckMeta>): number | null {
  const base = weightedScore(results, metas)
  if (base == null) return null
  const caps = results.map((r) => r.cap).filter((c): c is number => c != null)
  return caps.length ? Math.min(base, ...caps) : base
}

export function categoryScores(
  results: CheckResult[],
  metas: Map<string, CheckMeta>,
): Partial<Record<Category, number | null>> {
  const out: Partial<Record<Category, number | null>> = {}
  for (const cat of CATEGORIES) {
    const inCat = results.filter((r) => metas.get(r.id)?.category === cat)
    if (inCat.length || [...metas.values()].some((m) => m.category === cat)) {
      out[cat] = weightedScore(inCat, metas)
    }
  }
  return out
}

export function gradeOf(score: number | null): Grade {
  if (score == null) return "unknown"
  if (score >= 80) return "trusted"
  if (score >= 50) return "caution"
  return "risky"
}

/** Coverage below this cannot be graded "trusted" (lowered to "caution"). */
export const MIN_TRUSTED_COVERAGE = 0.5

/** A skipped check that does not apply to this merchant (excluded from coverage). */
export function isNotApplicable(r: CheckResult): boolean {
  return r.status === "skipped" && r.data?.not_applicable === true
}

/**
 * Σ weight(checks with a score) / Σ weight(all checks except not_applicable).
 * While a scan runs, unfinished checks count as applicable, so the value grows.
 */
export function coverageOf(results: CheckResult[], metas: Map<string, CheckMeta>): number {
  const na = new Set(results.filter(isNotApplicable).map((r) => r.id))
  let applicable = 0
  for (const m of metas.values()) if (!na.has(m.id)) applicable += m.weight
  let scored = 0
  for (const r of results) if (r.score != null) scored += metas.get(r.id)?.weight ?? 1
  return applicable > 0 ? Math.min(1, scored / applicable) : 0
}

/** Grade with the coverage rule applied (docs/ARCHITECTURE.md § Coverage). */
export function gradeWithCoverage(score: number | null, coverage: number): Grade {
  const g = gradeOf(score)
  return g === "trusted" && coverage < MIN_TRUSTED_COVERAGE ? "caution" : g
}

export function lowCoverageWarning(coverage: number): string {
  return `Only ${Math.round(coverage * 100)}% of the applicable checks produced a result, so the grade cannot be "Trusted".`
}

export const GRADE_LABEL: Record<Grade, string> = {
  trusted: "Trusted",
  caution: "Caution",
  risky: "Risky",
  unknown: "Unknown",
}

export const GRADE_BLURB: Record<Grade, string> = {
  trusted: "Signals are consistent with a legitimate merchant.",
  caution: "Some signals need your attention before you pay.",
  risky: "Strong warning signs. Do not pay before verifying this merchant.",
  unknown: "Not enough signals to judge this merchant.",
}
