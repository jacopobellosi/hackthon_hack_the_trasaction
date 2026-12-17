// Mirror of demo/backend/app/core/models.py — keep in sync (contract: docs/ARCHITECTURE.md).

export const STATUSES = ["pass", "warn", "fail", "error", "skipped"] as const
export type Status = (typeof STATUSES)[number]

export const CATEGORIES = ["identity", "domain", "payments", "reputation", "content"] as const
export type Category = (typeof CATEGORIES)[number]

export const KINDS = ["deterministic", "agentic"] as const
export type Kind = (typeof KINDS)[number]

export interface CheckMeta {
  id: string
  name: string
  description: string
  category: Category
  kind: Kind
  weight: number
  depends_on: string[]
}

export interface Evidence {
  label: string
  value: string
  url: string | null
}

/** Where a result comes from: read from a source, judged by an LLM, demo data, or no data. */
export type Basis = "observed" | "inferred" | "simulated" | "missing"

export interface CheckResult {
  id: string
  status: Status
  /** 0–100, null when skipped/error (left out of the overall score). */
  score: number | null
  summary: string
  details: string[]
  evidence: Evidence[]
  data: Record<string, unknown>
  /** Set only for critical findings: the overall score cannot exceed it. */
  cap: number | null
  duration_ms: number
  /** Set by the backend runner; null for not-applicable checks. */
  basis?: Basis | null
  /** ISO time: the live check failed and this earlier result is shown instead. */
  cached_at?: string | null
}

export interface CapApplied {
  check_id: string
  cap: number
  reason: string
}

export type Grade = "trusted" | "caution" | "risky" | "unknown"

export interface ScanSummary {
  scan_id: string
  url: string
  domain: string
  score: number | null
  grade: Grade
  /** Python dict[Category, int | None]: a category may be missing. */
  category_scores: Partial<Record<Category, number | null>>
  caps_applied: CapApplied[]
  /** Scan-level notes, e.g. the homepage could not be loaded (default empty). */
  warnings: string[]
  results: CheckResult[]
  duration_ms: number
  /** Scored weight / weight of applicable checks (not_applicable skips excluded), 0–1. */
  coverage: number
  /** ISO time of the original scan when this report was replayed from the cache. */
  cached_at?: string | null
}

export interface ScanStarted {
  scan_id: string
  url: string
  domain: string
  iban_provided: boolean
  checks: CheckMeta[]
}

// ---- HTTP API ---------------------------------------------------------------

/** POST /api/scans body. The IBAN travels only here, never in a URL. */
export interface ScanCreate {
  url: string
  iban?: string | null
  /** Ignore a recent cached scan of the same URL. */
  fresh?: boolean
}

/** POST /api/scans → 201. */
export interface ScanCreated {
  scan_id: string
}

// ---- SSE events (GET /api/scans/{scan_id}/events) ---------------------------

export interface CheckStarted {
  id: string
}

export interface ScanError {
  message: string
}

export type ScanEvent =
  | { event: "scan.started"; data: ScanStarted }
  | { event: "check.started"; data: CheckStarted }
  | { event: "check.completed"; data: CheckResult }
  | { event: "scan.completed"; data: ScanSummary }
  | { event: "scan.error"; data: ScanError }

export type ScanEventName = ScanEvent["event"]
