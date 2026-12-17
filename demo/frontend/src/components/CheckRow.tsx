import { useEffect, useState } from "react"
import { ChevronDown, ExternalLink, ShieldAlert } from "lucide-react"

import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import type { CheckState } from "@/hooks/useScan"
import { gradeOf, isNotApplicable } from "@/lib/scoring"
import type { CheckMeta, CheckResult } from "@/lib/types"
import { GRADE_BG_SOFT, GRADE_TEXT, STATUS_LABEL, formatDuration } from "@/lib/ui"
import { cn } from "@/lib/utils"

import { BasisBadge } from "./BasisBadge"
import { KindBadge } from "./KindBadge"
import { StatusIcon } from "./StatusIcon"

interface CheckRowProps {
  meta: CheckMeta
  check: CheckState
  names: Map<string, string>
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function CheckRow({ meta, check, names, open, onOpenChange }: CheckRowProps) {
  const result = check.state === "done" ? check.result : null
  const na = result != null && isNotApplicable(result)
  return (
    <Collapsible open={open && !!result} onOpenChange={onOpenChange} disabled={!result}>
      <div
        className={cn(
          "rounded-xl border bg-card transition-colors",
          na && "border-dashed bg-card/50 opacity-60 hover:opacity-100 focus-within:opacity-100",
          check.state === "running" && "border-foreground/15 shadow-sm",
          result?.cap != null && "border-risky/30",
        )}
      >
        <CollapsibleTrigger
          className={cn(
            "flex w-full items-center gap-3 rounded-xl px-4 py-3 text-left outline-none",
            "focus-visible:ring-3 focus-visible:ring-ring/50 enabled:hover:bg-muted/40",
          )}
          aria-label={`${meta.name}${result ? `: ${result.summary}` : ""}`}
        >
          <StatusIcon check={check} />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="font-medium">{meta.name}</span>
              <KindBadge kind={meta.kind} />
              {result && <BasisBadge basis={result.basis} cachedAt={result.cached_at} />}
              {result?.cap != null && (
                <span className="inline-flex h-5 items-center gap-1 rounded-full bg-risky/10 px-1.5 text-[11px] font-medium text-risky">
                  <ShieldAlert className="size-3" aria-hidden />
                  Caps score at {result.cap}
                </span>
              )}
            </div>
            <RowSubtitle meta={meta} check={check} names={names} />
          </div>
          <ScorePill result={result} />
          <ChevronDown
            className={cn(
              "size-4 shrink-0 text-muted-foreground transition-transform",
              open && result && "rotate-180",
              !result && "invisible",
            )}
            aria-hidden
          />
        </CollapsibleTrigger>
        {result && (
          <CollapsibleContent className="overflow-hidden data-[state=closed]:animate-collapsible-up data-[state=open]:animate-collapsible-down">
            <CheckDetails meta={meta} result={result} names={names} />
          </CollapsibleContent>
        )}
      </div>
    </Collapsible>
  )
}

function RowSubtitle({ meta, check, names }: { meta: CheckMeta; check: CheckState; names: Map<string, string> }) {
  if (check.state === "done")
    return <p className="mt-0.5 text-sm text-muted-foreground line-clamp-2">{check.result.summary}</p>
  if (check.state === "running")
    return (
      <p className="mt-0.5 flex items-center gap-2 text-sm text-muted-foreground">
        <span className="animate-pulse">
          {meta.kind === "agentic" ? "AI agent is researching…" : "Running…"}
        </span>
        <Elapsed since={check.since} />
      </p>
    )
  const waitingFor = meta.depends_on.map((d) => names.get(d) ?? d)
  return (
    <p className="mt-0.5 text-sm text-muted-foreground/70">
      {waitingFor.length ? `Waiting for ${waitingFor.join(", ")}` : "Queued"}
    </p>
  )
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 100)
    return () => window.clearInterval(t)
  }, [])
  return <span className="font-mono text-xs tabular-nums">{((now - since) / 1000).toFixed(1)} s</span>
}

function ScorePill({ result }: { result: CheckResult | null }) {
  if (!result) return null
  if (result.score == null)
    return (
      <span className="shrink-0 rounded-md px-2 py-0.5 text-xs font-medium text-muted-foreground">
        {isNotApplicable(result) ? "Not applicable" : STATUS_LABEL[result.status]}
      </span>
    )
  const grade = gradeOf(result.score)
  return (
    <span
      className={cn(
        "min-w-10 shrink-0 rounded-md px-2 py-0.5 text-center text-sm font-semibold tabular-nums",
        GRADE_BG_SOFT[grade],
        GRADE_TEXT[grade],
      )}
      title="Check score (0–100)"
    >
      {result.score}
    </span>
  )
}

function CheckDetails({ meta, result, names }: { meta: CheckMeta; result: CheckResult; names: Map<string, string> }) {
  return (
    <div className="space-y-4 border-t px-4 py-4 pl-12 text-sm">
      <p className="text-muted-foreground">{meta.description}</p>

      {result.details.length > 0 && (
        <ul className="list-disc space-y-1 pl-4 marker:text-muted-foreground/60">
          {result.details.map((d, i) => (
            <li key={i}>{d}</li>
          ))}
        </ul>
      )}

      {result.evidence.length > 0 && (
        <div>
          <h4 className="mb-1.5 text-xs font-medium tracking-wide text-muted-foreground uppercase">Evidence</h4>
          <dl className="grid grid-cols-[minmax(7rem,auto)_1fr] gap-x-4 gap-y-1.5 rounded-lg bg-muted/50 px-3 py-2.5">
            {result.evidence.map((e, i) => (
              <div key={i} className="contents">
                <dt className="text-muted-foreground">{e.label}</dt>
                <dd className="min-w-0 font-mono text-[13px] break-words">
                  {e.url ? (
                    <a
                      href={e.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1 underline decoration-foreground/25 underline-offset-2 hover:decoration-foreground"
                    >
                      {e.value}
                      <ExternalLink className="size-3 shrink-0" aria-hidden />
                      <span className="sr-only">(opens in a new tab)</span>
                    </a>
                  ) : (
                    e.value
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>{meta.kind === "agentic" ? "Agentic (AI) check" : "Deterministic check"}</span>
        <span>Weight ×{meta.weight}</span>
        {meta.depends_on.length > 0 && (
          <span>Uses: {meta.depends_on.map((d) => names.get(d) ?? d).join(", ")}</span>
        )}
        <span>Took {formatDuration(result.duration_ms)}</span>
      </div>
    </div>
  )
}
