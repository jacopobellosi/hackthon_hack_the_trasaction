import { useCallback, useEffect, useReducer, useRef } from "react"

import { startScan, type CancelScan, type ClientScanEvent, type ScanParams } from "@/lib/scan"
import type { CheckResult, ScanStarted, ScanSummary } from "@/lib/types"

export type Phase = "idle" | "connecting" | "scanning" | "done" | "error"

export type CheckState =
  | { state: "pending" }
  | { state: "running"; since: number }
  | { state: "done"; result: CheckResult }

export interface ScanState {
  phase: Phase
  params: ScanParams | null
  started: ScanStarted | null
  checks: Record<string, CheckState>
  summary: ScanSummary | null
  error: string | null
  /** Input rejected by the backend (HTTP 400): shown inline in the form. */
  formError: string | null
}

const initial: ScanState = {
  phase: "idle",
  params: null,
  started: null,
  checks: {},
  summary: null,
  error: null,
  formError: null,
}

type Action = { type: "start"; params: ScanParams } | { type: "event"; event: ClientScanEvent } | { type: "reset" }

function reducer(s: ScanState, a: Action): ScanState {
  switch (a.type) {
    case "reset":
      return initial
    case "start":
      return { ...initial, phase: "connecting", params: a.params }
    case "event": {
      const { event, data } = a.event
      switch (event) {
        case "scan.started":
          return {
            ...s,
            phase: "scanning",
            started: data,
            checks: Object.fromEntries(data.checks.map((c) => [c.id, { state: "pending" } as CheckState])),
          }
        case "check.started":
          return { ...s, checks: { ...s.checks, [data.id]: { state: "running", since: Date.now() } } }
        case "check.completed":
          return { ...s, checks: { ...s.checks, [data.id]: { state: "done", result: data } } }
        case "scan.completed": {
          // The summary is authoritative: fill in any result we may have missed.
          const checks = { ...s.checks }
          for (const r of data.results) checks[r.id] = { state: "done", result: r }
          return { ...s, phase: "done", summary: data, checks }
        }
        case "scan.error":
          return { ...s, phase: "error", error: data.message }
        case "scan.rejected":
          return { ...initial, params: s.params, formError: data.message }
      }
    }
  }
}

export function useScan() {
  const [state, dispatch] = useReducer(reducer, initial)
  const cancelRef = useRef<CancelScan | null>(null)

  const stop = useCallback(() => {
    cancelRef.current?.()
    cancelRef.current = null
  }, [])

  const run = useCallback(
    (params: ScanParams) => {
      stop()
      dispatch({ type: "start", params })
      cancelRef.current = startScan(params, (event) => dispatch({ type: "event", event }))
    },
    [stop],
  )

  const reset = useCallback(() => {
    stop()
    dispatch({ type: "reset" })
  }, [stop])

  useEffect(() => stop, [stop])

  return { state, run, reset }
}
