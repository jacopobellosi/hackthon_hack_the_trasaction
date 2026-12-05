import type { Grade } from "@/lib/types"

import type { Decision } from "./agentData"

/**
 * Scripted traffic for the "Live console" page: a simulation of what a payment
 * provider would see. Every merchant, agent, price and score is fictional.
 */

export type RowStatus = "pass" | "warn" | "fail"

export interface Row {
  /** 1 = Screen (merchant level), 2 = Attest, 3 = Evaluate (this basket, at payment). */
  stage: 1 | 2 | 3
  label: string
  value: string
  status: RowStatus
}

export interface Template {
  key: string
  merchant: string
  domain: string
  product: string
  amount: number
  /** Merchant-level score after the screen. */
  screenScore: number
  /** Score a week ago, when it differs. */
  previous?: number
  /** Final score and decision, after the basket was evaluated at payment. */
  score: number
  grade: Grade
  decision: Decision
  rows: Row[]
  reasons: string[]
  /** What the agent tells the buyer. Empty when KYM stays silent. */
  say: string
}

const DECISION_OF = (score: number): Decision => (score >= 80 ? "proceed" : score >= 50 ? "ask_user" : "block")
const STATUS_OF: Record<Decision, RowStatus> = { proceed: "pass", ask_user: "warn", block: "fail" }

interface Seed {
  key: string
  merchant: string
  domain: string
  product: string
  amount: number
  screenScore: number
  previous?: number
  score: number
  /** Overrides for single rows, by label. */
  screen?: Record<string, [RowStatus, string]>
  basket?: Record<string, [RowStatus, string]>
  /** Clean values that differ per merchant. */
  age: string
  gap: string
  reasons?: string[]
  say?: string
}

function build(s: Seed): Template {
  const pick = (
    over: Record<string, [RowStatus, string]> | undefined,
    stage: 1 | 3,
    label: string,
    value: string,
  ): Row => {
    const o = over?.[label]
    return { stage, label, status: o ? o[0] : "pass", value: o ? o[1] : value }
  }
  const attest = DECISION_OF(s.screenScore)
  const decision = DECISION_OF(s.score)
  const rows: Row[] = [
    pick(s.screen, 1, "Legal entity", "Matches the onboarding record"),
    pick(s.screen, 1, "Domain", `${s.age}, no lookalike`),
    pick(s.screen, 1, "Blocklists", "Not listed"),
    pick(s.screen, 1, "Price history", "Within 3% of its own prices for 90 days"),
    pick(s.screen, 1, "Payout account", "Unchanged for over a year"),
    pick(s.screen, 1, "Refunds and disputes", "0.3% in the last 30 days"),
    pick(s.screen, 1, "Order velocity", "Normal for this merchant"),
    {
      stage: 2,
      label: "Signed attestation",
      value: `score ${s.screenScore} · ${attest.replace("_", " ")} · Ed25519, issued today`,
      status: STATUS_OF[attest],
    },
    pick(s.basket, 3, "Landed price vs market", `${s.gap} the median for the same GTIN`),
    pick(s.basket, 3, "Total vs advertised", "Checkout total equals the feed price"),
    {
      stage: 3,
      label: "Payment token",
      value:
        decision === "proceed"
          ? "Honoured"
          : decision === "ask_user"
            ? "On hold until the buyer confirms"
            : "Not honoured, no money moves",
      status: STATUS_OF[decision],
    },
  ]
  return {
    key: s.key,
    merchant: s.merchant,
    domain: s.domain,
    product: s.product,
    amount: s.amount,
    screenScore: s.screenScore,
    previous: s.previous,
    score: s.score,
    grade: s.score >= 80 ? "trusted" : s.score >= 50 ? "caution" : "risky",
    decision,
    rows,
    reasons: s.reasons ?? [],
    say: s.say ?? "",
  }
}

const SEEDS: Seed[] = [
  {
    key: "corte",
    merchant: "Corte Digitale",
    domain: "cortedigitale.it",
    product: "iPad Air 11-inch, 128 GB",
    amount: 645,
    screenScore: 92,
    score: 92,
    age: "Registered 9 years ago",
    gap: "1% below",
  },
  {
    key: "nordlys",
    merchant: "Nordlys Tech",
    domain: "nordlys-tech.eu",
    product: "Sony WH-1000XM6",
    amount: 395.9,
    screenScore: 89,
    score: 89,
    age: "Registered 6 years ago",
    gap: "1% below",
  },
  {
    key: "bit",
    merchant: "Bit & Bottega",
    domain: "bitbottega.it",
    product: "Dyson V15 Detect",
    amount: 599,
    screenScore: 90,
    score: 90,
    age: "Registered 7 years ago",
    gap: "2% above",
  },
  {
    key: "piazza",
    merchant: "Piazza Hi-Fi",
    domain: "piazzahifi.it",
    product: "Sony WH-1000XM6",
    amount: 409,
    screenScore: 90,
    score: 90,
    age: "Registered 12 years ago",
    gap: "2% above",
  },
  {
    key: "casa",
    merchant: "Casa Faro",
    domain: "casafaro.it",
    product: "Dyson V15 Detect",
    amount: 579,
    screenScore: 86,
    score: 86,
    age: "Registered 4 years ago",
    gap: "2% below",
  },
  {
    key: "mattoni",
    merchant: "Piazza dei Mattoni",
    domain: "piazzamattoni.it",
    product: "Lego Millennium Falcon 75192",
    amount: 799.99,
    screenScore: 93,
    score: 93,
    age: "Registered 8 years ago",
    gap: "3% below",
  },
  {
    key: "sonora",
    merchant: "Sonora Shop",
    domain: "sonorashop.it",
    product: "Sony WH-1000XM6",
    amount: 229,
    screenScore: 87,
    score: 61,
    age: "Registered 5 years ago",
    gap: "",
    basket: {
      "Landed price vs market": ["warn", "229.00 € delivered, 43% below the median of 4 other sellers"],
    },
    reasons: ["landed_price_below_market"],
    say: "This price is far below every other seller of the exact same model. Do you want to go ahead?",
  },
  {
    key: "aspira",
    merchant: "Aspira Outlet",
    domain: "aspiraoutlet.com",
    product: "Dyson V15 Detect",
    amount: 538.9,
    screenScore: 58,
    previous: 66,
    score: 58,
    age: "Registered 2 years ago",
    gap: "4% below",
    screen: {
      "Legal entity": ["warn", "VAT number on the site belongs to another company"],
      "Refunds and disputes": ["warn", "4.1% in the last 30 days, and rising"],
    },
    reasons: ["legal_entity_mismatch", "refund_rate_rising"],
    say: "The VAT number on this shop's site belongs to a different company, and more buyers than usual are asking for refunds. Do you want to go ahead?",
  },
  {
    key: "lumera",
    merchant: "Lumera Store",
    domain: "lumerastore.it",
    product: "iPad Air 11-inch, 128 GB",
    amount: 379,
    screenScore: 24,
    previous: 64,
    score: 24,
    age: "Registered 5 months ago",
    gap: "",
    screen: {
      Domain: ["warn", "Registered 5 months ago, no lookalike"],
      "Price history": ["fail", "118 of 131 products cut by 41% on 1 December, no sale declared"],
      "Payout account": ["fail", "Replaced 3 days ago"],
      "Order velocity": ["fail", "9 times the usual orders in four days"],
    },
    basket: {
      "Landed price vs market": ["fail", "379.00 € delivered, 41% below the median of 3 other sellers"],
    },
    reasons: ["price_drop_unexplained", "payout_account_changed", "order_velocity"],
    say: "This shop cut almost all its prices and changed its bank account this week. I did not send the payment.",
  },
]

export const TEMPLATES: Record<string, Template> = Object.fromEntries(SEEDS.map((s) => [s.key, build(s)]))

/** Background traffic: mostly clean, as it would be. */
export const AUTO: string[] = [
  "corte",
  "nordlys",
  "bit",
  "sonora",
  "piazza",
  "casa",
  "mattoni",
  "lumera",
  "nordlys",
  "corte",
  "aspira",
  "bit",
]

export const AGENTS = ["Nova", "Atlas", "Juno", "Mira"]

/** Cases the presenter can send on demand. */
export const TRIGGERS: { key: string; label: string }[] = [
  { key: "corte", label: "A normal purchase" },
  { key: "sonora", label: "A price far below the market" },
  { key: "lumera", label: "A shop that changed overnight" },
]

export const WATCHLIST: { merchant: string; from: number; to: number; why: string }[] = [
  { merchant: "Lumera Store", from: 64, to: 24, why: "Prices cut 41% outside any sale, payout account replaced" },
  { merchant: "Aspira Outlet", from: 66, to: 58, why: "Refund requests rising for two weeks" },
  { merchant: "Casa Faro", from: 84, to: 86, why: "Another month of clean deliveries" },
]
