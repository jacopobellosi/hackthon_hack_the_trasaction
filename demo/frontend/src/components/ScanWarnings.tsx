import { Info } from "lucide-react"

/** Scan-level notes from ScanSummary.warnings (e.g. homepage not reachable). */
export function ScanWarnings({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null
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
      </div>
    </div>
  )
}
