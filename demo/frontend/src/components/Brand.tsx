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

export function Header({ mock, onHome }: { mock: boolean; onHome: () => void }) {
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5">
      <button
        type="button"
        onClick={onHome}
        className="flex items-center gap-2.5 rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        aria-label="KYM home"
      >
        <Logo className="size-8" />
        <span className="text-lg font-semibold tracking-tight">KYM</span>
        <span className="hidden text-sm text-muted-foreground sm:inline">Know Your Merchant</span>
      </button>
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
