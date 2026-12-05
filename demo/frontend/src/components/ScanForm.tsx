import { useId, useState, type FormEvent } from "react"
import { ArrowRight, Globe, LoaderCircle } from "lucide-react"

import { Button } from "@/components/ui/button"
import type { ScanParams } from "@/lib/scan"
import { cn } from "@/lib/utils"

export interface Example {
  label: string
  url: string
  /** Demo fixtures may carry a test IBAN; the form itself no longer asks for one. */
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
  const [localError, setError] = useState<string | null>(null)
  const error = localError ?? serverError ?? null
  const ids = { url: useId(), err: useId() }

  const submit = (params: ScanParams) => {
    const u = params.url.trim()
    if (!/^(https?:\/\/)?[^\s/]+\.[^\s]{2,}/i.test(u)) {
      setError("Enter a website address, e.g. www.negozio.it")
      return
    }
    setError(null)
    onSubmit({ url: u, iban: params.iban || undefined })
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    submit({ url })
  }

  const runExample = (ex: Example) => {
    setUrl(ex.url)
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

      {examples.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 px-1 text-sm text-muted-foreground">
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

      {error && (
        <p id={ids.err} role="alert" className="px-1 text-sm text-destructive">
          {error}
        </p>
      )}
    </form>
  )
}
