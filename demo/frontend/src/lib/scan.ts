// Scan client (docs/ARCHITECTURE.md § HTTP API):
//   1. POST /api/scans {url, iban?}  → 201 {scan_id}  |  400 {detail}
//   2. EventSource GET /api/scans/{scan_id}/events    (404 = unknown/expired)
// The IBAN travels only in the POST body, never in a URL.
// In mock mode the same events are replayed from local fixtures.
import { replayMockScan } from "./mock/replay"
import type { ScanCreate, ScanCreated, ScanEvent, ScanEventName } from "./types"

export interface ScanParams {
  url: string
  iban?: string
  /** Skip the backend's cached copy of a recent scan. */
  fresh?: boolean
}

/**
 * Contract events, plus one client-side event: `scan.rejected` when the scan
 * could not be created because of the input (HTTP 400). Shown inline in the form.
 */
export type ClientScanEvent = ScanEvent | { event: "scan.rejected"; data: { message: string } }

export type ScanListener = (event: ClientScanEvent) => void
/** Stops the scan (aborts the request / closes the stream / cancels the replay). */
export type CancelScan = () => void

const EVENT_NAMES: ScanEventName[] = [
  "scan.started",
  "check.started",
  "check.completed",
  "scan.completed",
  "scan.error",
]

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ""

/** Mock mode: `?mock=1` in the page URL or VITE_MOCK=1 at build time. */
export function isMockMode(): boolean {
  const q = new URLSearchParams(window.location.search).get("mock")
  if (q != null) return q !== "0" && q !== "false"
  return import.meta.env.VITE_MOCK === "1" || import.meta.env.VITE_MOCK === "true"
}

/** Replay speed multiplier for mock mode (`?speed=2` = twice as fast). */
function mockSpeed(): number {
  const s = Number(new URLSearchParams(window.location.search).get("speed"))
  return Number.isFinite(s) && s > 0 ? s : 1
}

export function startScan(params: ScanParams, onEvent: ScanListener): CancelScan {
  if (isMockMode()) return replayMockScan(params, onEvent, mockSpeed())

  const abort = new AbortController()
  let closeStream: CancelScan | null = null
  let cancelled = false

  createScan(params, abort.signal)
    .then((res) => {
      if (cancelled) return
      if ("rejected" in res) onEvent({ event: "scan.rejected", data: { message: res.rejected } })
      else if ("error" in res) onEvent({ event: "scan.error", data: { message: res.error } })
      else closeStream = streamScan(res.scan_id, onEvent)
    })
    .catch(() => {
      if (!cancelled)
        onEvent({ event: "scan.error", data: { message: BACKEND_DOWN } })
    })

  return () => {
    cancelled = true
    abort.abort()
    closeStream?.()
  }
}

const BACKEND_DOWN =
  "Could not reach the KYM backend. Is it running on port 8000? (Tip: add ?mock=1 to the page URL for demo data.)"

type CreateResult = ScanCreated | { rejected: string } | { error: string }

async function createScan({ url, iban, fresh }: ScanParams, signal: AbortSignal): Promise<CreateResult> {
  const body: ScanCreate = { url, iban: iban || null, fresh: !!fresh }
  const res = await fetch(`${API_BASE}/api/scans`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
    signal,
  })
  const json: unknown = await res.json().catch(() => null)
  if (res.ok && json && typeof (json as ScanCreated).scan_id === "string") return json as ScanCreated
  const detail = detailOf(json)
  if (res.status === 400 || res.status === 422)
    return { rejected: detail ?? "The website address or IBAN is not valid." }
  // The Vite proxy answers 5xx when the backend is down.
  if (res.status >= 500 && !detail) return { error: BACKEND_DOWN }
  return { error: detail ?? `The backend answered ${res.status} ${res.statusText}.` }
}

/** FastAPI errors: `{detail: string}` or, for validation, `{detail: [{msg}]}`. */
function detailOf(json: unknown): string | null {
  const d = (json as { detail?: unknown } | null)?.detail
  if (typeof d === "string") return d
  if (Array.isArray(d))
    return d.map((e) => (e as { msg?: string })?.msg).filter(Boolean).join("; ") || null
  return null
}

function streamScan(scanId: string, onEvent: ScanListener): CancelScan {
  const es = new EventSource(`${API_BASE}/api/scans/${encodeURIComponent(scanId)}/events`)

  let started = false
  let finished = false
  const finish = () => {
    finished = true
    es.close()
  }

  for (const name of EVENT_NAMES) {
    es.addEventListener(name, (msg: MessageEvent<string>) => {
      if (finished) return
      let data: unknown
      try {
        data = JSON.parse(msg.data)
      } catch {
        finish()
        onEvent({ event: "scan.error", data: { message: `Malformed "${name}" event from the backend.` } })
        return
      }
      if (name === "scan.started") started = true
      if (name === "scan.completed" || name === "scan.error") finish()
      onEvent({ event: name, data } as ScanEvent)
    })
  }

  // EventSource retries forever by default; a scan is one-shot, so any
  // transport error before the final event is fatal. EventSource cannot read
  // the HTTP status: an error before scan.started is most likely a 404
  // (unknown or expired scan), since the POST just succeeded.
  es.onerror = () => {
    if (finished) return
    finish()
    onEvent({
      event: "scan.error",
      data: {
        message: started
          ? "The connection to the KYM backend was lost during the scan."
          : "The scan could not be started: it was not found or has expired. Please run it again.",
      },
    })
  }

  return finish
}
