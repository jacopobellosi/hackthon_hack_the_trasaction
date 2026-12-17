import { Info, RefreshCw } from "lucide-react"

import { Button } from "@/components/ui/button"

/** Scan-level notes from ScanSummary.warnings (e.g. homepage not reachable, served from cache). */
export function ScanWarnings({ warnings, onFresh }: { warnings: string[]; onFresh?: () => void }) {
  if (warnings.length === 0 && !onFresh) return null
  return (
    <div className="flex gap-3 rounded-2xl border border-caution/30 bg-caution/8 px-4 py-3 text-sm animate-in fade-in">
      <Info className="mt-0.5 size-4 shrink-0 text-caution" aria-hidden />
      <div className="space-y-1">
        <p className="font-medium">Scan notes</p>
        <ul className="space-y-0.5 text-muted-foreground">
          {warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
        {onFresh && (
          <Button variant="outline" size="sm" className="mt-2" onClick={onFresh}>
            <RefreshCw className="size-3.5" aria-hidden />
            Run a fresh scan
          </Button>
        )}
      </div>
    </div>
  )
}
