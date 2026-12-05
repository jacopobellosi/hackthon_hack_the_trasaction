import type { ReactNode } from "react"

import type { Grade } from "@/lib/types"
import { GRADE_BG_SOFT, GRADE_TEXT } from "@/lib/ui"
import { cn } from "@/lib/utils"

/** Building blocks shared by the explanatory pages (For platforms, Agent use cases). */

export function PageHero({ eyebrow, title, children }: { eyebrow: string; title: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-3xl pt-10 text-center animate-in fade-in sm:pt-16">
      <p className="text-sm font-medium text-muted-foreground">{eyebrow}</p>
      <h1 className="mt-3 text-4xl font-semibold tracking-tight text-balance sm:text-5xl">{title}</h1>
      <p className="mx-auto mt-5 max-w-2xl text-lg text-muted-foreground text-balance">{children}</p>
    </div>
  )
}

export function Section({
  id,
  title,
  lead,
  children,
}: {
  id: string
  title: string
  lead?: ReactNode
  children: ReactNode
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="mt-20 scroll-mt-6">
      <div className="max-w-3xl">
        <h2 id={`${id}-title`} className="text-2xl font-semibold tracking-tight">
          {title}
        </h2>
        {lead && <p className="mt-2 text-muted-foreground">{lead}</p>}
      </div>
      <div className="mt-6">{children}</div>
    </section>
  )
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("rounded-2xl border bg-card p-5", className)}>{children}</div>
}

/** Small label. `tone` picks the colour family. */
export function Tag({
  tone = "neutral",
  className,
  children,
}: {
  tone?: "neutral" | "agent" | "kym" | Grade
  className?: string
  children: ReactNode
}) {
  const tones: Record<string, string> = {
    neutral: "border-border bg-muted/60 text-muted-foreground",
    agent: "border-agent/25 bg-agent/8 text-agent",
    kym: "border-foreground/15 bg-foreground text-background",
    trusted: cn("border-trusted/25", GRADE_BG_SOFT.trusted, GRADE_TEXT.trusted),
    caution: cn("border-caution/30", GRADE_BG_SOFT.caution, "text-foreground"),
    risky: cn("border-risky/25", GRADE_BG_SOFT.risky, GRADE_TEXT.risky),
    unknown: cn("border-unknown/25", GRADE_BG_SOFT.unknown, GRADE_TEXT.unknown),
  }
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center gap-1 rounded-full border px-2 text-[11px] font-medium leading-none whitespace-nowrap",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

export function CodeBlock({ title, note, code }: { title: string; note?: string; code: string }) {
  return (
    <figure className="min-w-0 overflow-hidden rounded-xl border bg-[oklch(0.2_0.01_260)] text-[oklch(0.93_0.01_260)]">
      <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-4 py-2 font-mono text-xs">
        <span>{title}</span>
        {note && <span className="text-white/55">{note}</span>}
      </figcaption>
      <pre className="overflow-x-auto p-4 font-mono text-[12.5px] leading-relaxed">
        <code>{code}</code>
      </pre>
    </figure>
  )
}

export const GRADE_NAME: Record<Grade, string> = {
  trusted: "Trusted",
  caution: "Caution",
  risky: "Risky",
  unknown: "Unknown",
}

/** Score + grade pill, same colours as the scan report. */
export function ScoreBadge({ score, grade, className }: { score: number; grade: Grade; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center gap-1.5 rounded-full px-2 text-xs font-medium whitespace-nowrap",
        GRADE_BG_SOFT[grade],
        className,
      )}
    >
      <span className={cn("size-2 rounded-full bg-current", GRADE_TEXT[grade])} aria-hidden />
      <span className="tabular-nums font-semibold">{score}</span>
      <span className="text-muted-foreground">{GRADE_NAME[grade]}</span>
    </span>
  )
}
