import {
  CircleCheck,
  CircleDashed,
  CircleMinus,
  CircleX,
  LoaderCircle,
  OctagonAlert,
  TriangleAlert,
} from "lucide-react"

import type { CheckState } from "@/hooks/useScan"
import { isNotApplicable } from "@/lib/scoring"
import { STATUS_LABEL } from "@/lib/ui"
import { cn } from "@/lib/utils"

export function StatusIcon({ check, className }: { check: CheckState; className?: string }) {
  const base = cn("size-5 shrink-0", className)
  if (check.state === "pending")
    return <CircleDashed className={cn(base, "text-muted-foreground/50")} aria-label="Queued" />
  if (check.state === "running")
    return <LoaderCircle className={cn(base, "animate-spin text-foreground/70")} aria-label="Running" />

  if (isNotApplicable(check.result))
    return <CircleMinus className={cn(base, "text-muted-foreground/35")} aria-label="Not applicable" />
  const status = check.result.status
  const label = STATUS_LABEL[status]
  switch (status) {
    case "pass":
      return <CircleCheck className={cn(base, "text-trusted")} aria-label={label} />
    case "warn":
      return <TriangleAlert className={cn(base, "text-caution")} aria-label={label} />
    case "fail":
      return <CircleX className={cn(base, "text-risky")} aria-label={label} />
    case "error":
      return <OctagonAlert className={cn(base, "text-muted-foreground")} aria-label={label} />
    case "skipped":
      return <CircleMinus className={cn(base, "text-muted-foreground/60")} aria-label={label} />
  }
}
