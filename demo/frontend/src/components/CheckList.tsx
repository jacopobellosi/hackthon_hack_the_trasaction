import { useMemo, useState } from "react"

import { Button } from "@/components/ui/button"
import type { CheckState } from "@/hooks/useScan"
import { gradeOf, isNotApplicable } from "@/lib/scoring"
import { CATEGORIES, type Category, type CheckMeta, type Status } from "@/lib/types"
import { CATEGORY_META, GRADE_TEXT } from "@/lib/ui"
import { cn } from "@/lib/utils"

import { CheckRow } from "./CheckRow"

interface CheckListProps {
  metas: CheckMeta[]
  checks: Record<string, CheckState>
  categoryScores: Partial<Record<Category, number | null>>
}

export function CheckList({ metas, checks, categoryScores }: CheckListProps) {
  const [open, setOpen] = useState<Set<string>>(new Set())
  const names = useMemo(() => new Map(metas.map((m) => [m.id, m.name])), [metas])

  const doneIds = metas.filter((m) => checks[m.id]?.state === "done").map((m) => m.id)
  const allOpen = doneIds.length > 0 && doneIds.every((id) => open.has(id))

  const toggle = (id: string, value: boolean) =>
    setOpen((prev) => {
      const next = new Set(prev)
      if (value) next.add(id)
      else next.delete(id)
      return next
    })

  return (
    <section aria-label="Checks" className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tally metas={metas} checks={checks} />
        <Button
          variant="ghost"
          size="sm"
          disabled={doneIds.length === 0}
          onClick={() => setOpen(allOpen ? new Set() : new Set(doneIds))}
        >
          {allOpen ? "Collapse all" : "Expand all"}
        </Button>
      </div>

      {CATEGORIES.map((cat) => {
        const inCat = metas.filter((m) => m.category === cat)
        if (inCat.length === 0) return null
        const { label, icon: Icon, blurb } = CATEGORY_META[cat]
        const score = categoryScores[cat] ?? null
        return (
          <div key={cat} className="space-y-2">
            <div className="flex items-baseline gap-2 px-1">
              <Icon className="size-4 self-center text-muted-foreground" aria-hidden />
              <h3 className="font-semibold">{label}</h3>
              <span className="text-sm text-muted-foreground">{blurb}</span>
              <span
                className={cn("ml-auto text-sm font-semibold tabular-nums", GRADE_TEXT[gradeOf(score)])}
                aria-label={`${label} score ${score ?? "not available"}`}
              >
                {score ?? "–"}
              </span>
            </div>
            <ul className="space-y-2">
              {inCat.map((m) => (
                <li key={m.id}>
                  <CheckRow
                    meta={m}
                    check={checks[m.id] ?? { state: "pending" }}
                    names={names}
                    open={open.has(m.id)}
                    onOpenChange={(v) => toggle(m.id, v)}
                  />
                </li>
              ))}
            </ul>
          </div>
        )
      })}
    </section>
  )
}

type TallyKey = Status | "na"

const TALLY: { status: TallyKey; label: [string, string]; dot: string }[] = [
  { status: "pass", label: ["passed", "passed"], dot: "bg-trusted" },
  { status: "warn", label: ["warning", "warnings"], dot: "bg-caution" },
  { status: "fail", label: ["failed", "failed"], dot: "bg-risky" },
  { status: "skipped", label: ["skipped", "skipped"], dot: "bg-muted-foreground/40" },
  { status: "error", label: ["error", "errors"], dot: "bg-muted-foreground" },
  { status: "na", label: ["not applicable", "not applicable"], dot: "bg-muted-foreground/20" },
]

function Tally({ metas, checks }: { metas: CheckMeta[]; checks: Record<string, CheckState> }) {
  const counts = new Map<TallyKey, number>()
  let done = 0
  for (const m of metas) {
    const c = checks[m.id]
    if (c?.state === "done") {
      done++
      const key: TallyKey = isNotApplicable(c.result) ? "na" : c.result.status
      counts.set(key, (counts.get(key) ?? 0) + 1)
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm" aria-live="polite">
      <span className="font-medium tabular-nums">
        {done}/{metas.length} checks
      </span>
      {TALLY.filter((t) => counts.get(t.status)).map((t) => (
        <span key={t.status} className="inline-flex items-center gap-1.5 text-muted-foreground">
          <span className={cn("size-2 rounded-full", t.dot)} aria-hidden />
          <span className="tabular-nums">{counts.get(t.status)}</span> {t.label[counts.get(t.status) === 1 ? 0 : 1]}
        </span>
      ))}
    </div>
  )
}
