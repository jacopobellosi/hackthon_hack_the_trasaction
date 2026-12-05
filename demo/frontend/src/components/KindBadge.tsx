import { Braces, Sparkles } from "lucide-react"

import type { Kind } from "@/lib/types"
import { cn } from "@/lib/utils"

export function KindBadge({ kind, className }: { kind: Kind; className?: string }) {
  const agentic = kind === "agentic"
  const Icon = agentic ? Sparkles : Braces
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center gap-1 rounded-full border px-1.5 text-[11px] font-medium leading-none",
        agentic
          ? "border-agent/25 bg-agent/8 text-agent"
          : "border-border bg-muted/60 text-muted-foreground",
        className,
      )}
      title={agentic ? "Agentic check: an AI agent researches and reasons" : "Deterministic check: rule-based, reproducible"}
    >
      <Icon className="size-3" aria-hidden />
      {agentic ? "AI agent" : "Rule"}
    </span>
  )
}
