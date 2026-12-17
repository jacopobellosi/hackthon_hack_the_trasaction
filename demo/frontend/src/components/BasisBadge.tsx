import { CircleDashed, Eye, FlaskConical, History, Lightbulb } from "lucide-react"

import type { Basis } from "@/lib/types"
import { cn } from "@/lib/utils"

const BASIS: Record<Basis, { label: string; title: string; icon: typeof Eye; cls: string }> = {
  observed: {
    label: "Observed",
    title: "Read directly from a source: registry, DNS, certificate, the page itself, a blacklist.",
    icon: Eye,
    cls: "border-trusted/25 bg-trusted/8 text-trusted",
  },
  inferred: {
    label: "Inferred",
    title: "An AI model read web sources and extracted this; every claim is grounded in a cited source.",
    icon: Lightbulb,
    cls: "border-agent/25 bg-agent/8 text-agent",
  },
  simulated: {
    label: "Simulated",
    title: "Demo data, not a real source. In production this comes from the payment provider or bank.",
    icon: FlaskConical,
    cls: "border-caution/30 bg-caution/8 text-caution",
  },
  missing: {
    label: "No data",
    title: "The check could not get data (service down, no key, page not found). Left out of the score.",
    icon: CircleDashed,
    cls: "border-border bg-muted/60 text-muted-foreground",
  },
}

export function BasisBadge({ basis, cachedAt }: { basis?: Basis | null; cachedAt?: string | null }) {
  if (!basis) return null
  const b = BASIS[basis]
  const Icon = cachedAt ? History : b.icon
  const date = cachedAt?.slice(0, 10)
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center gap-1 rounded-full border px-1.5 text-[11px] font-medium leading-none",
        b.cls,
      )}
      title={cachedAt ? `${b.title} The live check failed: result observed on ${date}.` : b.title}
    >
      <Icon className="size-3" aria-hidden />
      {cachedAt ? `${b.label} on ${date}` : b.label}
    </span>
  )
}
