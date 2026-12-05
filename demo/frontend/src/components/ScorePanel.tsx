import { Landmark, RotateCcw } from "lucide-react"

import { Button } from "@/components/ui/button"
import { GRADE_BLURB, GRADE_LABEL, MIN_TRUSTED_COVERAGE, gradeOf } from "@/lib/scoring"
import { CATEGORIES, type Category, type Grade } from "@/lib/types"
import { CATEGORY_META, GRADE_BG_SOFT, GRADE_TEXT, formatDuration } from "@/lib/ui"
import { cn } from "@/lib/utils"

import { ScoreGauge } from "./ScoreGauge"

interface ScorePanelProps {
  domain: string | null
  score: number | null
  grade: Grade
  final: boolean
  done: number
  total: number
  /** Checks that produced a score / checks that apply to this merchant. */
  scored: number
  applicable: number
  /** ScanSummary.coverage (0–1), null while scanning. */
  coverage: number | null
  categoryScores: Partial<Record<Category, number | null>>
  ibanProvided: boolean
  durationMs: number | null
  onNewScan: () => void
}

export function ScorePanel(p: ScorePanelProps) {
  const running = !p.final
  return (
    <div className="rounded-3xl border bg-card p-6 shadow-sm sm:p-8">
      <div className="flex flex-col items-center text-center">
        <p className="mb-5 max-w-full truncate font-mono text-sm text-muted-foreground" title={p.domain ?? undefined}>
          {p.domain ?? "Connecting…"}
        </p>
        <ScoreGauge score={p.score} grade={p.grade} size={208} busy={running} />
        <div className="mt-5 space-y-1.5" aria-live="polite">
          {p.final ? (
            <>
              <span
                className={cn(
                  "inline-block rounded-full px-3 py-1 text-sm font-semibold tracking-wide uppercase",
                  GRADE_BG_SOFT[p.grade],
                  GRADE_TEXT[p.grade],
                )}
              >
                {GRADE_LABEL[p.grade]}
              </span>
              <p className="text-balance text-muted-foreground">{GRADE_BLURB[p.grade]}</p>
            </>
          ) : (
            <>
              <p className="font-medium">Scanning…</p>
              <p className="text-sm text-muted-foreground">
                {p.score == null ? "Waiting for the first results" : "Live estimate, updates as checks finish"} ·{" "}
                <span className="tabular-nums">
                  {p.done}/{p.total}
                </span>
              </p>
            </>
          )}
        </div>
        {running && p.total > 0 && (
          <div className="mt-4 h-1 w-full overflow-hidden rounded-full bg-muted" aria-hidden>
            <div
              className="h-full rounded-full bg-foreground/70 transition-[width] duration-500"
              style={{ width: `${(p.done / p.total) * 100}%` }}
            />
          </div>
        )}
      </div>

      {p.final && p.coverage != null && (
        <Coverage coverage={p.coverage} scored={p.scored} applicable={p.applicable} />
      )}

      <div className="mt-7 grid grid-cols-5 gap-1 border-t pt-6">
        {CATEGORIES.filter((c) => c in p.categoryScores).map((cat) => {
          const s = p.categoryScores[cat] ?? null
          return (
            <div key={cat} className="flex flex-col items-center gap-1.5">
              <ScoreGauge score={s} grade={gradeOf(s)} size={52} />
              <span className="text-xs text-muted-foreground">{CATEGORY_META[cat].label}</span>
            </div>
          )
        })}
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t pt-5 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <Landmark className="size-3.5" aria-hidden />
          {p.ibanProvided ? "IBAN checked against the company" : "No IBAN checked"}
        </span>
        {p.durationMs != null && <span>Scan took {formatDuration(p.durationMs)}</span>}
        {p.final && (
          <Button variant="outline" size="sm" onClick={p.onNewScan} className="w-full">
            <RotateCcw /> New scan
          </Button>
        )}
      </div>
    </div>
  )
}

function Coverage({ coverage, scored, applicable }: { coverage: number; scored: number; applicable: number }) {
  const pct = Math.round(coverage * 100)
  const low = coverage < MIN_TRUSTED_COVERAGE
  return (
    <div className="mt-6" title="Share of the applicable checks (by weight) that produced a score">
      <div className="flex items-baseline justify-between text-sm">
        <span className="font-medium">Coverage</span>
        <span className={cn("font-semibold tabular-nums", low ? "text-caution" : "text-foreground")}>{pct}%</span>
      </div>
      <div
        className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted"
        role="progressbar"
        aria-label="Coverage"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={cn("h-full rounded-full transition-[width] duration-700", low ? "bg-caution" : "bg-foreground/60")}
          style={{ width: `${pct}%` }}
        />
      </div>
      <p className="mt-1.5 text-xs text-muted-foreground">
        {scored} of {applicable} applicable checks produced a score
        {low && ". Too little evidence for a \"Trusted\" grade"}
      </p>
    </div>
  )
}
