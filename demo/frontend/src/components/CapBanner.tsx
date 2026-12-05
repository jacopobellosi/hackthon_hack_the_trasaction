import { ShieldAlert } from "lucide-react"

import type { CapApplied } from "@/lib/types"

export function CapBanner({ caps, names }: { caps: CapApplied[]; names: Map<string, string> }) {
  if (caps.length === 0) return null
  const [main, ...others] = [...caps].sort((a, b) => a.cap - b.cap)
  return (
    <div
      role="alert"
      className="flex gap-4 rounded-2xl border border-risky/30 bg-risky/8 p-4 text-risky sm:p-5 animate-in fade-in slide-in-from-top-2"
    >
      <ShieldAlert className="mt-0.5 size-7 shrink-0" aria-hidden />
      <div className="min-w-0 space-y-1">
        <p className="text-lg font-semibold leading-snug">
          Score capped at {main.cap}: {main.reason}
        </p>
        <p className="text-sm text-foreground/75">
          A critical finding from <strong className="font-medium">{names.get(main.check_id) ?? main.check_id}</strong>{" "}
          limits the overall score, whatever the other checks say.
        </p>
        {others.length > 0 && (
          <ul className="space-y-0.5 pt-1 text-sm text-foreground/75">
            {others.map((c) => (
              <li key={c.check_id}>
                Also capped at {c.cap} by {names.get(c.check_id) ?? c.check_id}: {c.reason}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
