import { useEffect, useId, useRef, useState, type FormEvent } from "react"
import { ArrowRight, ChevronDown, Globe, Landmark, LoaderCircle } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { isValidIban, maskIban, normalizeIban } from "@/lib/iban"
import type { ScanParams } from "@/lib/scan"
import { cn } from "@/lib/utils"

export interface Example {
  label: string
  url: string
  iban?: string
}

interface ScanFormProps {
  busy: boolean
  /** Input rejected by the backend (HTTP 400 detail). */
  serverError?: string | null
  onSubmit: (params: ScanParams) => void
  examples?: Example[]
}

export function ScanForm({ busy, serverError, onSubmit, examples = [] }: ScanFormProps) {
  const [url, setUrl] = useState("")
  const [iban, setIban] = useState("")
  const [ibanOpenState, setIbanOpen] = useState(false)
  const [localError, setError] = useState<string | null>(null)
  const error = localError ?? serverError ?? null
  const ibanInput = useRef<HTMLInputElement>(null)

  // Backend rejected the IBAN (400): re-open the panel and focus the field.
  const ibanRejected = !localError && !!serverError && /iban/i.test(serverError)
  const [dismissedError, setDismissedError] = useState<string | null>(null)
  const ibanOpen = ibanOpenState || (ibanRejected && dismissedError !== serverError)
  const onIbanOpenChange = (open: boolean) => {
    setIbanOpen(open)
    if (!open) setDismissedError(serverError ?? null)
  }
  useEffect(() => {
    if (!ibanRejected) return
    const raf = requestAnimationFrame(() => ibanInput.current?.focus())
    return () => cancelAnimationFrame(raf)
  }, [ibanRejected, serverError])
  const ids = { url: useId(), iban: useId(), ibanHelp: useId(), err: useId() }

  const submit = (params: ScanParams) => {
    const u = params.url.trim()
    if (!/^(https?:\/\/)?[^\s/]+\.[^\s]{2,}/i.test(u)) {
      setError("Enter a website address, e.g. www.negozio.it")
      return
    }
    const ib = params.iban ? normalizeIban(params.iban) : ""
    if (ib && !isValidIban(ib)) {
      setError("This IBAN doesn't look valid. Check it or leave the field empty.")
      setIbanOpen(true)
      return
    }
    setError(null)
    setDismissedError(null)
    setIbanOpen(false) // keep the results above the fold; the value is kept
    onSubmit({ url: u, iban: ib || undefined })
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    submit({ url, iban })
  }

  const runExample = (ex: Example) => {
    setUrl(ex.url)
    setIban(ex.iban ?? "")
    submit({ url: ex.url, iban: ex.iban })
  }

  return (
    <form onSubmit={handleSubmit} className="w-full space-y-3" noValidate>
      <div
        className={cn(
          "flex items-center gap-2 rounded-2xl border bg-card p-2 pl-4 shadow-sm transition-shadow",
          "focus-within:border-ring focus-within:ring-4 focus-within:ring-ring/20",
          error && "border-destructive/60",
        )}
      >
        <Globe className="size-5 shrink-0 text-muted-foreground" aria-hidden />
        <label htmlFor={ids.url} className="sr-only">
          Merchant website
        </label>
        <input
          id={ids.url}
          type="text"
          inputMode="url"
          autoComplete="url"
          spellCheck={false}
          autoFocus
          placeholder="Paste a shop URL, e.g. www.negozio.it"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? ids.err : undefined}
          className="h-12 min-w-0 flex-1 bg-transparent text-lg outline-none placeholder:text-muted-foreground/70"
        />
        <Button type="submit" size="lg" disabled={busy} className="h-12 rounded-xl px-5 text-base">
          {busy ? <LoaderCircle className="animate-spin" /> : <ArrowRight />}
          {busy ? "Scanning" : "Scan"}
        </Button>
      </div>

      <Collapsible open={ibanOpen} onOpenChange={onIbanOpenChange}>
        <div className="flex flex-wrap items-center justify-between gap-2 px-1">
          <CollapsibleTrigger className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50">
            <Landmark className="size-4" aria-hidden />
            {ibanOpen
              ? "IBAN you were asked to pay"
              : iban.trim()
                ? <>Paying to IBAN <span className="font-mono">{maskIban(iban)}</span></>
                : "Asked to pay by bank transfer? Add the IBAN (optional)"}
            <ChevronDown className={cn("size-4 transition-transform", ibanOpen && "rotate-180")} aria-hidden />
          </CollapsibleTrigger>
          {examples.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-sm text-muted-foreground">
              <span>Try</span>
              {examples.map((ex) => (
                <button
                  key={ex.label}
                  type="button"
                  disabled={busy}
                  onClick={() => runExample(ex)}
                  className="rounded-full border bg-card px-2.5 py-0.5 font-mono text-xs text-foreground/80 outline-none hover:border-foreground/30 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
                >
                  {ex.label}
                </button>
              ))}
            </div>
          )}
        </div>
        <CollapsibleContent className="overflow-hidden data-[state=closed]:animate-collapsible-up data-[state=open]:animate-collapsible-down">
          <div className="mt-3 rounded-2xl border bg-card p-4">
            <label htmlFor={ids.iban} className="text-sm font-medium">
              IBAN
            </label>
            <input
              id={ids.iban}
              ref={ibanInput}
              aria-invalid={ibanRejected}
              type="text"
              autoComplete="off"
              spellCheck={false}
              placeholder="IT60 X054 2811 1010 0000 0123 456"
              value={iban}
              onChange={(e) => setIban(e.target.value.toUpperCase())}
              aria-describedby={ibanRejected ? `${ids.err} ${ids.ibanHelp}` : ids.ibanHelp}
              className="mt-1.5 h-11 w-full rounded-lg border bg-background px-3 font-mono tracking-wide outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
            />
            <p id={ids.ibanHelp} className="mt-2 text-sm text-muted-foreground">
              We check that the account holder's name matches the company behind the website (Verification
              of Payee, mandatory in the EU since October 2025). Paying a private person instead of the shop
              is a classic scam. Sandbox only: use test IBANs, never real account data.
            </p>
          </div>
        </CollapsibleContent>
      </Collapsible>

      {error && (
        <p id={ids.err} role="alert" className="px-1 text-sm text-destructive">
          {error}
        </p>
      )}
    </form>
  )
}
