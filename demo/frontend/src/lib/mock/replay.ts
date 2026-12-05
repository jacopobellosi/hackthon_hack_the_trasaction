// Replays a fixture as the same SSE event sequence the backend emits:
// scan.started → (check.started / check.completed)* → scan.completed.
// Checks run in dependency waves, like the backend runner.
import type { CancelScan, ScanListener, ScanParams } from "../scan"
import { capsOf, categoryScores, coverageOf, gradeWithCoverage, lowCoverageWarning, MIN_TRUSTED_COVERAGE, overallScore } from "../scoring"
import type { CheckMeta, CheckResult, ScanEvent } from "../types"
import { fakeShopFixture, trustedFixture, type FixtureInput } from "./fixtures"
import { MOCK_METAS } from "./metas"

const SUSPICIOUS_TLDS = new Set(["shop", "top", "xyz", "online", "store", "site", "buzz", "click"])

/** Demo shortcuts shown under the input in mock mode. */
export const MOCK_EXAMPLES = [
  { label: "bottegaverdi.it", url: "https://www.bottegaverdi.it", iban: "IT60X0542811101000000123456" },
  { label: "amaz0n-offerte.shop", url: "https://amaz0n-offerte.shop", iban: "IT42L1234512345123456789012" },
]

function parseUrl(raw: string): URL | null {
  const s = raw.trim()
  if (!s) return null
  try {
    const u = new URL(/^https?:\/\//i.test(s) ? s : `https://${s}`)
    return u.hostname.includes(".") ? u : null
  } catch {
    return null
  }
}

/** Fake shop for lookalike-ish domains (digits, hyphens, cheap TLDs), trusted otherwise. */
function pickFixture(input: FixtureInput) {
  const host = input.domain
  const tld = host.split(".").pop() ?? ""
  const label = host.split(".").slice(0, -1).join(".")
  const suspicious = /\d/.test(label) || label.includes("-") || SUSPICIOUS_TLDS.has(tld)
  return suspicious ? fakeShopFixture(input) : trustedFixture(input)
}

interface Timed {
  at: number
  event: ScanEvent
}

function buildTimeline(metas: CheckMeta[], results: CheckResult[]): { timeline: Timed[]; end: number } {
  const byId = new Map(results.map((r) => [r.id, r]))
  const endAt = new Map<string, number>()
  const timeline: Timed[] = []

  // Resolve start times in dependency order (metas are topologically sorted).
  metas.forEach((m, i) => {
    const res = byId.get(m.id)
    if (!res) return
    const depsEnd = Math.max(0, ...m.depends_on.map((d) => endAt.get(d) ?? 0))
    const start = depsEnd + 60 + i * 25
    const end = start + res.duration_ms
    endAt.set(m.id, end)
    timeline.push({ at: start, event: { event: "check.started", data: { id: m.id } } })
    timeline.push({ at: end, event: { event: "check.completed", data: res } })
  })

  timeline.sort((a, b) => a.at - b.at)
  return { timeline, end: Math.max(0, ...endAt.values()) }
}

/** `?sparse=1`: most checks cannot run (no API keys, site not readable): shows the coverage rule. */
function sparseMode(): boolean {
  return new URLSearchParams(window.location.search).get("sparse") === "1"
}

const SPARSE_SKIPPED = new Set([
  "safe_browsing",
  "urlhaus",
  "online_reputation",
  "site_content_audit",
  "price_anomaly",
  "return_policy",
  "payment_methods",
  "tls_security",
])

function sparse(results: CheckResult[]): CheckResult[] {
  return results.map((r) =>
    SPARSE_SKIPPED.has(r.id) && r.data?.not_applicable !== true
      ? {
          ...r,
          status: "skipped",
          score: null,
          cap: null,
          summary: "Could not run (simulated: API key missing or site not readable).",
          details: [],
          evidence: [],
          data: {},
          duration_ms: 3,
        }
      : r,
  )
}

export function replayMockScan(params: ScanParams, onEvent: ScanListener, speed = 1): CancelScan {
  const timers: number[] = []
  const at = (ms: number, fn: () => void) => timers.push(window.setTimeout(fn, ms / speed))
  const cancel = () => timers.forEach((t) => window.clearTimeout(t))

  const u = parseUrl(params.url)
  if (!u) {
    // Same as the backend's 400 on POST /api/scans: shown inline in the form.
    at(300, () =>
      onEvent({ event: "scan.rejected", data: { message: `"${params.url}" is not a valid website address.` } }),
    )
    return cancel
  }
  const domain = u.hostname.replace(/^www\./, "")
  if (/unreachable|offline/.test(domain)) {
    at(900, () =>
      onEvent({ event: "scan.error", data: { message: `Site unreachable: DNS lookup failed for ${u.hostname}.` } }),
    )
    return cancel
  }

  const url = u.toString()
  const iban = params.iban?.trim() || undefined
  const scanId = `mock-${Math.random().toString(36).slice(2, 10)}`
  const metas = MOCK_METAS
  const fixture = pickFixture({ url, domain, iban })
  const results = sparseMode() ? sparse(fixture.results) : fixture.results
  const warnings = fixture.warnings ?? []
  const { timeline, end } = buildTimeline(metas, results)

  at(150, () =>
    onEvent({
      event: "scan.started",
      data: { scan_id: scanId, url, domain, iban_provided: Boolean(iban), checks: metas },
    }),
  )
  for (const t of timeline) at(150 + t.at, () => onEvent(t.event))

  const metaMap = new Map(metas.map((m) => [m.id, m]))
  const ordered = metas.map((m) => results.find((r) => r.id === m.id)).filter((r): r is CheckResult => !!r)
  const score = overallScore(ordered, metaMap)
  const caps = capsOf(ordered).sort((a, b) => a.cap - b.cap)
  const coverage = coverageOf(ordered, metaMap)
  const allWarnings = coverage < MIN_TRUSTED_COVERAGE ? [...warnings, lowCoverageWarning(coverage)] : warnings
  at(150 + end + 250, () =>
    onEvent({
      event: "scan.completed",
      data: {
        scan_id: scanId,
        url,
        domain,
        score,
        grade: gradeWithCoverage(score, coverage),
        category_scores: categoryScores(ordered, metaMap),
        caps_applied: caps,
        warnings: allWarnings,
        coverage: Math.round(coverage * 1000) / 1000,
        results: ordered,
        duration_ms: end + 250,
      },
    }),
  )
  return cancel
}
