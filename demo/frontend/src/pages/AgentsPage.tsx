import { useState } from "react"
import {
  ArrowRight,
  Ban,
  Bot,
  Check,
  CircleHelp,
  Landmark,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  User,
  X,
  type LucideIcon,
} from "lucide-react"

import { Card, PageHero, ScoreBadge, Section, Tag } from "@/components/Page"
import { PriceHistoryChart } from "@/components/PriceHistoryChart"
import { hrefOf } from "@/lib/route"
import type { Grade } from "@/lib/types"
import { CATEGORY_META, GRADE_TEXT } from "@/lib/ui"
import { cn } from "@/lib/utils"

import {
  FLAGS,
  LOOP,
  PRICE_HISTORY,
  PROTOCOLS,
  SCENARIOS,
  SCORE_HISTORY,
  type Decision,
  type Flag,
  type Offer,
  type Scenario,
} from "./agentData"

const eur = (n: number) => `${n.toFixed(2)} €`

const OUTCOME: Record<Decision, { label: string; grade: Grade; icon: LucideIcon }> = {
  proceed: { label: "Proceeds", grade: "trusted", icon: ShieldCheck },
  ask_user: { label: "Asks the buyer", grade: "caution", icon: CircleHelp },
  block: { label: "Blocks", grade: "risky", icon: Ban },
}

/** What a shopping agent does with KYM, shown on concrete purchases. */
export function AgentsPage() {
  return (
    <article className="pb-8">
      <PageHero
        eyebrow="Agent use cases"
        title={
          <>
            What a shopping agent checks <span className="text-muted-foreground">before it answers.</span>
          </>
        }
      >
        A person notices when a shop feels wrong. An agent sees a product, a price and a pay button. These are the
        purchases where that difference costs money, and what the agent says once it can ask KYM.
      </PageHero>

      <Section
        id="protocols"
        title="The protocols agents already use"
        lead="Each one solves a real problem. All of them verify the buyer's side or the payment. None tells the agent whether the merchant deserves the money."
      >
        <div className="overflow-x-auto rounded-2xl border bg-card">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-medium">Protocol</th>
                <th className="px-4 py-3 font-medium">What it does</th>
                <th className="px-4 py-3 font-medium">What it verifies</th>
                <th className="px-4 py-3 text-center font-medium">Is the merchant trustworthy?</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {PROTOCOLS.map((p) => (
                <tr key={p.name} className="align-top">
                  <th scope="row" className="px-4 py-3 font-normal">
                    <span className="font-semibold">{p.name}</span>
                    <span className="block text-xs text-muted-foreground">{p.full}</span>
                    <span className="block text-xs text-muted-foreground">{p.by}</span>
                  </th>
                  <td className="px-4 py-3 text-muted-foreground">{p.does}</td>
                  <td className="px-4 py-3">{p.verifies}</td>
                  <td className="px-4 py-3 text-center">
                    <span className="inline-flex items-center gap-1 text-muted-foreground">
                      <X className="size-4" aria-hidden />
                      Not covered
                    </span>
                  </td>
                </tr>
              ))}
              <tr className="bg-foreground/[0.03] align-top">
                <th scope="row" className="px-4 py-3 font-normal">
                  <span className="font-semibold">KYM</span>
                  <span className="block text-xs text-muted-foreground">Know Your Merchant</span>
                  <span className="block text-xs text-muted-foreground">An ACP extension, this project</span>
                </th>
                <td className="px-4 py-3 text-muted-foreground">
                  Grades the merchant from public signals and, inside the payment provider, from its behaviour over
                  time. The grade travels signed inside the checkout.
                </td>
                <td className="px-4 py-3 font-medium">The merchant, to the agent.</td>
                <td className="px-4 py-3 text-center">
                  <span className="inline-flex items-center gap-1 font-medium text-trusted">
                    <Check className="size-4" aria-hidden />
                    Yes
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="mt-4 max-w-3xl text-sm text-muted-foreground">
          KYM does not compete with any of them. It rides on ACP as a negotiated extension, and its answer can sit
          next to an AP2 mandate or a network token in the same purchase.
        </p>
      </Section>

      <Section
        id="loop"
        title="Where the check happens"
        lead="The same six steps in every purchase below. KYM answers in three of them."
      >
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          {LOOP.map((s, i) => (
            <li
              key={s.title}
              className={cn("rounded-2xl border bg-card p-4", s.kym && "border-foreground/25 shadow-sm")}
            >
              <p className="text-xs text-muted-foreground tabular-nums">Step {i + 1}</p>
              <p className="mt-1 font-medium">{s.title}</p>
              <p className="mt-1 text-sm text-muted-foreground">{s.text}</p>
              <Tag tone={s.kym ? "kym" : "neutral"} className="mt-3">
                {s.via}
              </Tag>
            </li>
          ))}
        </ol>
        <p className="mt-4 text-sm text-muted-foreground">
          The three KYM moments are explained from the provider's side in{" "}
          <a href={hrefOf("platforms")} className="font-medium text-foreground underline underline-offset-4">
            For platforms
          </a>
          .
        </p>
      </Section>

      <Section
        id="scenarios"
        title="Five purchases"
        lead="The buyer asks, the agent screens the merchants, then answers. Pick a case to see what KYM returned and what the agent says."
      >
        <Scenarios />
      </Section>

      <Section
        id="flags"
        title="Every flag, with examples"
        lead="What can make an agent stop or ask. Three real-world examples for each, and the sentence the buyer hears."
      >
        <FlagGroup
          icon={Sparkles}
          title="Visible from outside"
          text="Tier 1. Any agent can get these for any shop."
          flags={FLAGS.filter((f) => f.tier === 1)}
        />
        <FlagGroup
          icon={Landmark}
          title="Visible only to the payment provider"
          text="Tier 2. These need history and a view across merchants."
          flags={FLAGS.filter((f) => f.tier === 2)}
          className="mt-10"
        />
      </Section>

      <p className="mt-16 text-center text-xs text-muted-foreground">
        All merchants, prices and scores on this page are fictional and for illustration only.
      </p>
    </article>
  )
}

// ── Scenarios ────────────────────────────────────────────────────────────────

function Scenarios() {
  const [active, setActive] = useState(SCENARIOS[0].id)
  const s = SCENARIOS.find((x) => x.id === active) ?? SCENARIOS[0]
  return (
    <div>
      <div role="tablist" aria-label="Purchases" className="flex flex-wrap gap-2">
        {SCENARIOS.map((x, i) => {
          const selected = x.id === s.id
          return (
            <button
              key={x.id}
              type="button"
              role="tab"
              id={`tab-${x.id}`}
              aria-selected={selected}
              aria-controls="scenario-panel"
              onClick={() => setActive(x.id)}
              className={cn(
                "flex items-center gap-2 rounded-full border px-3.5 py-2 text-sm font-medium outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50",
                selected ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-muted",
              )}
            >
              <span className={cn("tabular-nums", selected ? "opacity-70" : "text-muted-foreground")}>{i + 1}</span>
              {x.tab}
              <span
                className={cn("size-2 rounded-full bg-current", GRADE_TEXT[OUTCOME[x.outcome].grade])}
                aria-hidden
              />
            </button>
          )
        })}
      </div>
      <div id="scenario-panel" role="tabpanel" aria-labelledby={`tab-${s.id}`} className="mt-5">
        <ScenarioView key={s.id} s={s} />
      </div>
    </div>
  )
}

function ScenarioView({ s }: { s: Scenario }) {
  const out = OUTCOME[s.outcome]
  return (
    <div className="rounded-3xl border bg-card/60 p-5 animate-in fade-in sm:p-7">
      <div className="flex flex-wrap items-center gap-2">
        <Tag tone={out.grade}>
          <out.icon className="size-3" aria-hidden />
          {out.label}
        </Tag>
        <Tag>{s.tier === 1 ? "Tier 1 · public signals are enough" : "Tier 2 · needs provider data"}</Tag>
      </div>
      <h3 className="mt-3 text-2xl font-semibold tracking-tight">{s.title}</h3>
      <p className="mt-1 max-w-3xl text-muted-foreground">{s.summary}</p>

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        {/* conversation */}
        <div className="grid gap-3">
          <div className="flex justify-end gap-2">
            <p className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm text-primary-foreground">
              {s.user}
            </p>
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-muted" title="Buyer">
              <User className="size-4" aria-hidden />
            </span>
          </div>

          <ol className="ml-10 grid gap-1.5 rounded-xl border border-dashed p-3 text-xs" aria-label="What the agent did">
            {s.trace.map((t) => (
              <li key={t.text} className="flex flex-wrap items-center gap-2">
                <Tag tone={t.kym ? "kym" : "neutral"}>{t.via}</Tag>
                <span className="text-muted-foreground">{t.text}</span>
              </li>
            ))}
          </ol>

          <div className="flex gap-2">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-agent/10 text-agent" title="Shopping agent">
              <Bot className="size-4" aria-hidden />
            </span>
            <div className="grid max-w-[92%] gap-2 rounded-2xl rounded-bl-md border bg-card px-4 py-3 text-sm">
              {s.agent.map((p) => (
                <p key={p}>{p}</p>
              ))}
            </div>
          </div>
        </div>

        {/* what KYM returned */}
        <div>
          <p className="text-xs font-medium text-muted-foreground">What KYM returned · {s.product}</p>
          <ul className="mt-2 grid gap-2">
            {s.offers.map((o) => (
              <OfferRow key={o.domain} o={o} />
            ))}
          </ul>
        </div>
      </div>

      {s.history && <HistoryBlock />}

      {s.whyProvider && (
        <div className="mt-6 rounded-2xl border bg-card p-5">
          <p className="flex items-center gap-2 font-medium">
            <Landmark className="size-4 text-muted-foreground" aria-hidden />
            Why this needs the payment provider
          </p>
          <ul className="mt-3 grid gap-2 text-sm text-muted-foreground md:grid-cols-3 md:gap-5">
            {s.whyProvider.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-6 grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-risky/25 bg-risky/5 p-4">
          <p className="flex items-center gap-2 text-sm font-medium">
            <TriangleAlert className="size-4 text-risky" aria-hidden />
            Without KYM
          </p>
          <p className="mt-1 text-sm text-muted-foreground">{s.without}</p>
        </div>
        <div className="rounded-2xl border bg-card p-4">
          <p className="flex items-center gap-2 text-sm font-medium">
            <ShieldAlert className="size-4 text-muted-foreground" aria-hidden />
            At checkout and payment
          </p>
          <p className="mt-1 text-sm text-muted-foreground">{s.atPayment}</p>
        </div>
      </div>
    </div>
  )
}

function OfferRow({ o }: { o: Offer }) {
  const landed = o.price + o.shipping
  return (
    <li
      className={cn(
        "rounded-xl border bg-card p-3.5",
        o.chosen && "border-trusted/40 ring-1 ring-trusted/20",
        o.decision === "block" && "border-risky/30",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <p className={cn("font-medium", o.decision === "block" && "line-through decoration-risky/60")}>{o.merchant}</p>
          <p className="truncate font-mono text-xs text-muted-foreground">{o.domain}</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-right">
            <p className="font-semibold tabular-nums">{eur(landed)}</p>
            <p className="text-xs text-muted-foreground tabular-nums">
              {o.shipping > 0 ? `${eur(o.price)} + ${eur(o.shipping)} shipping` : "shipping included"} · {o.delivery}
            </p>
          </div>
          <ScoreBadge score={o.score} grade={o.grade} />
        </div>
      </div>
      {o.flags.length > 0 && (
        <ul className="mt-3 grid gap-1.5 border-t pt-3 text-sm">
          {o.flags.map((f) => (
            <li key={f.text} className="flex gap-2">
              <TriangleAlert className={cn("mt-0.5 size-3.5 shrink-0", GRADE_TEXT[o.grade])} aria-hidden />
              <span>{f.text}</span>
            </li>
          ))}
        </ul>
      )}
      {o.chosen && (
        <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-trusted">
          <Check className="size-3.5" aria-hidden />
          Recommended by the agent
        </p>
      )}
    </li>
  )
}

function HistoryBlock() {
  // Index of 1 Dec and of the Black Friday week in PRICE_HISTORY.
  const breakAt = PRICE_HISTORY.findIndex((p) => p.date.startsWith("1 Dec"))
  const from = PRICE_HISTORY.findIndex((p) => p.date.startsWith("23 Nov"))
  return (
    <div className="mt-6 grid items-start gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="rounded-2xl border bg-card p-5">
        <p className="font-medium">Price of the same iPad, last 120 days</p>
        <p className="mb-4 text-sm text-muted-foreground">
          The Black Friday dip is shared by the whole market. The December cut is not.
        </p>
        <PriceHistoryChart
          data={PRICE_HISTORY}
          merchantName="Lumera Store"
          sale={{ from, to: breakAt - 1, label: "Black Friday week" }}
          breakAt={breakAt}
        />
      </div>
      <div className="rounded-2xl border bg-card p-5">
        <p className="font-medium">How the grade moved</p>
        <p className="text-sm text-muted-foreground">Same shop, same identity checks. Only its behaviour changed.</p>
        <ol className="mt-4 grid gap-3">
          {SCORE_HISTORY.map((h, i) => (
            <li key={h.label} className="flex items-start gap-3">
              <span className="w-16 shrink-0 pt-0.5 text-xs text-muted-foreground tabular-nums">{h.label}</span>
              <div className="min-w-0">
                <span className="flex items-center gap-2">
                  <ScoreBadge score={h.score} grade={h.grade} />
                  {i > 0 && (
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {h.score - SCORE_HISTORY[i - 1].score}
                    </span>
                  )}
                </span>
                <p className="mt-1 text-sm text-muted-foreground">{h.note}</p>
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-4 flex items-center gap-2 border-t pt-4 text-sm font-medium">
          Moderate risk
          <ArrowRight className="size-4 text-muted-foreground" aria-hidden />
          <span className="text-risky">Severe risk</span>
          <span className="font-normal text-muted-foreground">in five days</span>
        </p>
      </div>
    </div>
  )
}

// ── Flags ────────────────────────────────────────────────────────────────────

function FlagGroup({
  icon: Icon,
  title,
  text,
  flags,
  className,
}: {
  icon: LucideIcon
  title: string
  text: string
  flags: Flag[]
  className?: string
}) {
  return (
    <div className={className}>
      <div className="flex items-center gap-3">
        <span className="grid size-9 place-items-center rounded-xl bg-muted">
          <Icon className="size-4" aria-hidden />
        </span>
        <div>
          <h3 className="font-semibold tracking-tight">{title}</h3>
          <p className="text-sm text-muted-foreground">{text}</p>
        </div>
      </div>
      <ul className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {flags.map((f) => (
          <FlagCard key={f.id} f={f} />
        ))}
      </ul>
    </div>
  )
}

function FlagCard({ f }: { f: Flag }) {
  const { icon: Icon, label } = CATEGORY_META[f.category]
  return (
    <li>
      <Card className="flex h-full flex-col">
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Icon className="size-3.5" aria-hidden />
            {label}
          </span>
          {f.effect && <Tag tone="risky">{f.effect}</Tag>}
        </div>
        <p className="mt-2 font-medium">{f.name}</p>
        <p className="mt-1 text-sm text-muted-foreground">{f.why}</p>
        <ul className="mt-3 grid gap-1.5 text-sm">
          {f.examples.map((e) => (
            <li key={e} className="flex gap-2">
              <span className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground" aria-hidden />
              <span>{e}</span>
            </li>
          ))}
        </ul>
        <p className="mt-auto flex gap-2 pt-4 text-sm">
          <Bot className="mt-0.5 size-4 shrink-0 text-agent" aria-hidden />
          <span className="italic">“{f.says}”</span>
        </p>
      </Card>
    </li>
  )
}
