import { Braces, Sparkles } from "lucide-react"

import { CATEGORIES } from "@/lib/types"
import { CATEGORY_META } from "@/lib/ui"

/** Shown before the first scan: what KYM checks and how. */
export function Intro() {
  return (
    <section aria-label="How KYM works" className="mx-auto mt-16 grid max-w-4xl gap-10">
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {CATEGORIES.map((c) => {
          const { label, icon: Icon, blurb } = CATEGORY_META[c]
          return (
            <li key={c} className="rounded-2xl border bg-card/70 p-4">
              <Icon className="size-5 text-muted-foreground" aria-hidden />
              <p className="mt-3 font-medium">{label}</p>
              <p className="text-sm text-muted-foreground">{blurb}</p>
            </li>
          )
        })}
      </ul>
      <div className="grid gap-6 text-sm sm:grid-cols-2">
        <div className="flex gap-3">
          <Braces className="mt-0.5 size-5 shrink-0 text-muted-foreground" aria-hidden />
          <p className="text-muted-foreground">
            <span className="font-medium text-foreground">Deterministic checks</span> query public registries
            and lists: P.IVA and VIES, domain age, lookalike domains, blocklists, Verification of Payee.
          </p>
        </div>
        <div className="flex gap-3">
          <Sparkles className="mt-0.5 size-5 shrink-0 text-agent" aria-hidden />
          <p className="text-muted-foreground">
            <span className="font-medium text-foreground">AI agents</span> research the merchant like a careful
            shopper would: reviews, forums, the site's own pages and its prices.
          </p>
        </div>
      </div>
    </section>
  )
}
