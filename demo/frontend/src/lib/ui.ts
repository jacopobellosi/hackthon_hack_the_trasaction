import {
  Building2,
  CreditCard,
  FileSearch,
  Globe,
  MessageSquareText,
  type LucideIcon,
} from "lucide-react"

import type { Category, Grade, Status } from "./types"

export const CATEGORY_META: Record<Category, { label: string; icon: LucideIcon; blurb: string }> = {
  identity: { label: "Identity", icon: Building2, blurb: "Who is behind the shop" },
  domain: { label: "Domain", icon: Globe, blurb: "Age, lookalikes, HTTPS" },
  payments: { label: "Payments", icon: CreditCard, blurb: "How and whom you pay" },
  reputation: { label: "Reputation", icon: MessageSquareText, blurb: "Blocklists and reviews" },
  content: { label: "Content", icon: FileSearch, blurb: "What the site says and sells" },
}

/** Tailwind classes per grade (colors defined in index.css). */
export const GRADE_TEXT: Record<Grade, string> = {
  trusted: "text-trusted",
  caution: "text-caution",
  risky: "text-risky",
  unknown: "text-unknown",
}

export const GRADE_BG_SOFT: Record<Grade, string> = {
  trusted: "bg-trusted/10",
  caution: "bg-caution/12",
  risky: "bg-risky/10",
  unknown: "bg-unknown/12",
}

export const GRADE_STROKE: Record<Grade, string> = {
  trusted: "var(--grade-trusted)",
  caution: "var(--grade-caution)",
  risky: "var(--grade-risky)",
  unknown: "var(--grade-unknown)",
}

export const STATUS_LABEL: Record<Status, string> = {
  pass: "Passed",
  warn: "Warning",
  fail: "Failed",
  error: "Error",
  skipped: "Skipped",
}

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0)} s`
}
