import { hrefOf, type Route } from "@/lib/route"
import { cn } from "@/lib/utils"

export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <circle cx="16" cy="16" r="12.5" fill="none" stroke="currentColor" strokeOpacity="0.15" strokeWidth="4" />
      <circle
        cx="16"
        cy="16"
        r="12.5"
        fill="none"
        stroke="var(--grade-trusted)"
        strokeWidth="4"
        strokeLinecap="round"
        strokeDasharray="78.5"
        strokeDashoffset="20"
        transform="rotate(-90 16 16)"
      />
      <path d="M11 16.5l3.2 3.2L21 13" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

const NAV: { route: Route; label: string; short: string }[] = [
  { route: "check", label: "Check a merchant", short: "Check" },
  { route: "platforms", label: "For platforms", short: "Platforms" },
  { route: "agents", label: "Agent use cases", short: "Agents" },
  { route: "live", label: "Live console", short: "Live" },
]

export function Header({ mock, route, onHome }: { mock: boolean; route: Route; onHome: () => void }) {
  return (
    <header className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 py-5">
      <a
        href={hrefOf("check")}
        onClick={onHome}
        className="flex items-center gap-2.5 rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        aria-label="KYM home"
      >
        <Logo className="size-8" />
        <span className="text-lg font-semibold tracking-tight">KYM</span>
        <span className="hidden text-sm text-muted-foreground lg:inline">Know Your Merchant</span>
      </a>
      <nav aria-label="Main" className="flex items-center gap-1 rounded-full border bg-card/70 p-1 text-sm">
        {NAV.map((n) => (
          <a
            key={n.route}
            href={hrefOf(n.route)}
            aria-current={route === n.route ? "page" : undefined}
            className={cn(
              "rounded-full px-3 py-1.5 font-medium outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50",
              route === n.route
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            <span className="sm:hidden">{n.short}</span>
            <span className="hidden sm:inline">{n.label}</span>
          </a>
        ))}
      </nav>
      {mock && (
        <span
          className="rounded-full border border-dashed px-2.5 py-0.5 text-xs text-muted-foreground"
          title="Results are replayed from local fixtures (?mock=1)"
        >
          Demo data
        </span>
      )}
    </header>
  )
}
