import { useMemo } from "react"

import { Header } from "@/components/Brand"
import { CapBanner } from "@/components/CapBanner"
import { CheckList } from "@/components/CheckList"
import { ErrorPanel } from "@/components/ErrorPanel"
import { Intro } from "@/components/Intro"
import { ScanForm } from "@/components/ScanForm"
import { ScanWarnings } from "@/components/ScanWarnings"
import { ScorePanel } from "@/components/ScorePanel"
import { useScan, type ScanState } from "@/hooks/useScan"
import { MOCK_EXAMPLES } from "@/lib/mock/replay"
import { useHashRoute } from "@/lib/route"
import { isMockMode } from "@/lib/scan"
import { capsOf, categoryScores, coverageOf, gradeWithCoverage, isNotApplicable, overallScore } from "@/lib/scoring"
import type { CheckResult } from "@/lib/types"
import { cn } from "@/lib/utils"
import { AgentsPage } from "@/pages/AgentsPage"
import { LivePage } from "@/pages/LivePage"
import { PlatformsPage } from "@/pages/PlatformsPage"

export default function App() {
  const { state, run, reset } = useScan()
  const route = useHashRoute()
  const mock = useMemo(() => isMockMode(), [])
  const idle = state.phase === "idle"
  const busy = state.phase === "connecting" || state.phase === "scanning"

  return (
    <div className="flex min-h-svh flex-col">
      <Header mock={mock} route={route} onHome={reset} />

      <main className="mx-auto w-full max-w-6xl flex-1 px-6 pb-16">
        {route === "platforms" && <PlatformsPage />}
        {route === "agents" && <AgentsPage />}
        {route === "live" && <LivePage />}
        {route === "check" && (
          <>
            <div className={cn("mx-auto max-w-3xl", idle ? "pt-14 sm:pt-24" : "pt-4")}>
              {idle && (
                <div className="mb-10 text-center animate-in fade-in">
                  <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
                    Know your merchant <span className="text-muted-foreground">before you pay.</span>
                  </h1>
                  <p className="mx-auto mt-5 max-w-xl text-lg text-muted-foreground text-balance">
                    Paste an online shop's address. KYM checks who is behind it, how old the domain is, whether
                    its name imitates a known brand and what the web says about it.
                  </p>
                </div>
              )}
              <ScanForm
                busy={busy}
                onSubmit={run}
                serverError={state.formError}
                examples={mock ? MOCK_EXAMPLES : []}
              />
            </div>

            {idle && <Intro />}
            {state.phase === "error" && (
              <ErrorPanel message={state.error ?? "Unknown error"} onRetry={() => state.params && run(state.params)} />
            )}
            {(busy || state.phase === "done") && <Report
                state={state}
                onNewScan={reset}
                onFresh={state.params ? () => run({ ...state.params!, fresh: true }) : undefined}
              />}
          </>
        )}
      </main>

      <footer className="mx-auto w-full max-w-6xl px-6 py-6 text-xs text-muted-foreground">
        KYM · Hack The Transaction 2026, Milan · Sandbox and test data only. A reputation score is a signal,
        not a guarantee.
      </footer>
    </div>
  )
}

function Report({
  state,
  onNewScan,
  onFresh,
}: {
  state: ScanState
  onNewScan: () => void
  onFresh?: () => void
}) {
  const metas = useMemo(() => state.started?.checks ?? [], [state.started])
  const metaMap = useMemo(() => new Map(metas.map((m) => [m.id, m])), [metas])
  const names = useMemo(() => new Map(metas.map((m) => [m.id, m.name])), [metas])

  const results: CheckResult[] = metas.flatMap((m) => {
    const c = state.checks[m.id]
    return c?.state === "done" ? [c.result] : []
  })

  // Final numbers come from the backend summary; before that, a live estimate
  // with the same formula (lib/scoring.ts).
  const s = state.summary
  const score = s ? s.score : overallScore(results, metaMap)
  // Live grade: coverage rule applied to the checks finished so far.
  const finishedMetas = new Map(results.flatMap((r) => (metaMap.has(r.id) ? [[r.id, metaMap.get(r.id)!]] : [])))
  const grade = s ? s.grade : gradeWithCoverage(score, coverageOf(results, finishedMetas))
  const coverage = s ? (s.coverage ?? coverageOf(results, metaMap)) : null
  const cats = s ? s.category_scores : categoryScores(results, metaMap)
  const caps = s ? s.caps_applied : capsOf(results)

  return (
    <div className="mt-10 space-y-6">
      <CapBanner caps={caps} names={names} />
      <div className="grid items-start gap-8 lg:grid-cols-[minmax(320px,380px)_1fr]">
        <aside className="space-y-4 lg:sticky lg:top-6">
          <ScorePanel
            domain={state.started?.domain ?? null}
            score={score}
            grade={grade}
            final={state.phase === "done"}
            done={results.length}
            total={metas.length}
            scored={results.filter((r) => r.score != null).length}
            applicable={metas.length - results.filter(isNotApplicable).length}
            coverage={coverage}
            categoryScores={cats}
            ibanProvided={state.started?.iban_provided ?? false}
            durationMs={s?.duration_ms ?? null}
            onNewScan={onNewScan}
          />
          <ScanWarnings warnings={s?.warnings ?? []} onFresh={s?.cached_at ? onFresh : undefined} />
        </aside>
        {metas.length > 0 ? (
          <CheckList metas={metas} checks={state.checks} categoryScores={cats} />
        ) : (
          <p className="py-10 text-center text-muted-foreground animate-pulse">Connecting to the scanner…</p>
        )}
      </div>
    </div>
  )
}
