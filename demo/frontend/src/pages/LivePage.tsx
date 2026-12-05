import { useEffect, useReducer } from "react"
import {
  ArrowRight,
  Ban,
  Bot,
  Check,
  CircleHelp,
  LoaderCircle,
  Pause,
  Play,
  Radio,
  Send,
  ShieldCheck,
  TriangleAlert,
  X,
  type LucideIcon,
} from "lucide-react"

import { Card, CodeBlock, PageHero, ScoreBadge, Section, Tag } from "@/components/Page"
import type { Grade } from "@/lib/types"
import { GRADE_TEXT } from "@/lib/ui"
import { cn } from "@/lib/utils"

import type { Decision } from "./agentData"
import { AGENTS, AUTO, TEMPLATES, TRIGGERS, WATCHLIST, type Row, type RowStatus, type Template } from "./liveData"

const eur = (n: number) => `${n.toFixed(2)} €`
const TICK_MS = 260
/** Idle ticks between two background payments. */
const GAP_TICKS = 5
const MAX_ROWS = 9

const DECISION: Record<Decision, { label: string; grade: Grade; icon: LucideIcon }> = {
  proceed: { label: "Allowed", grade: "trusted", icon: ShieldCheck },
  ask_user: { label: "Buyer asked", grade: "caution", icon: CircleHelp },
  block: { label: "Blocked", grade: "risky", icon: Ban },
}

const STAGES: { n: 1 | 2 | 3; mark: string; name: string; text: string }[] = [
  { n: 1, mark: "①", name: "Screen", text: "The merchant, from the provider's own records" },
  { n: 2, mark: "②", name: "Attest", text: "The signed grade placed in the checkout session" },
  { n: 3, mark: "③", name: "Evaluate", text: "This basket, at the moment of payment" },
]

// ── Simulation state ─────────────────────────────────────────────────────────

interface LiveEvent {
  id: number
  time: string
  agent: string
  key: string
  /** How many rows of the evaluation are visible. */
  revealed: number
  done: boolean
}

interface State {
  events: LiveEvent[]
  nextId: number
  autoIdx: number
  idle: number
  running: boolean
  queue: string[]
  /** Event the viewer clicked. null = follow the newest. */
  pinned: number | null
  totals: Record<Decision, number> & { stopped: number }
}

type Action =
  | { type: "tick"; time: string }
  | { type: "toggle" }
  | { type: "send"; key: string }
  | { type: "pin"; id: number | null }

const INITIAL: State = {
  events: [],
  nextId: 1,
  autoIdx: 0,
  idle: GAP_TICKS - 2,
  running: true,
  queue: [],
  pinned: null,
  totals: { proceed: 0, ask_user: 0, block: 0, stopped: 0 },
}

function spawn(s: State, key: string, time: string): State {
  const ev: LiveEvent = {
    id: s.nextId,
    time,
    agent: AGENTS[s.nextId % AGENTS.length],
    key,
    revealed: 0,
    done: false,
  }
  return { ...s, events: [ev, ...s.events].slice(0, MAX_ROWS), nextId: s.nextId + 1, idle: 0 }
}

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "toggle":
      return { ...s, running: !s.running }
    case "pin":
      return { ...s, pinned: a.id }
    case "send":
      // The presenter asked for a case: show it, then hold the traffic so it stays on screen.
      return { ...s, queue: [...s.queue, a.key], running: false, pinned: null }
    case "tick": {
      const active = s.events[0] && !s.events[0].done ? s.events[0] : null
      if (active) {
        const t = TEMPLATES[active.key]
        if (active.revealed < t.rows.length) {
          const next = { ...active, revealed: active.revealed + 1 }
          return { ...s, events: [next, ...s.events.slice(1)] }
        }
        return {
          ...s,
          events: [{ ...active, done: true }, ...s.events.slice(1)],
          totals: {
            ...s.totals,
            [t.decision]: s.totals[t.decision] + 1,
            stopped: s.totals.stopped + (t.decision === "block" ? t.amount : 0),
          },
        }
      }
      if (s.queue.length > 0) return spawn({ ...s, queue: s.queue.slice(1) }, s.queue[0], a.time)
      if (!s.running) return s
      if (s.idle + 1 < GAP_TICKS) return { ...s, idle: s.idle + 1 }
      return spawn({ ...s, autoIdx: s.autoIdx + 1 }, AUTO[s.autoIdx % AUTO.length], a.time)
    }
  }
}

const clock = () => new Date().toLocaleTimeString("en-GB", { hour12: false })

// ── Page ─────────────────────────────────────────────────────────────────────

/** A simulated provider console: agent payments arriving and KYM deciding on each one. */
export function LivePage() {
  const [s, dispatch] = useReducer(reducer, INITIAL)

  useEffect(() => {
    const id = window.setInterval(() => dispatch({ type: "tick", time: clock() }), TICK_MS)
    return () => window.clearInterval(id)
  }, [])

  const shown = s.events.find((e) => e.id === s.pinned) ?? s.events[0] ?? null
  const evaluated = s.totals.proceed + s.totals.ask_user + s.totals.block

  return (
    <article className="pb-8">
      <PageHero
        eyebrow="Live console · simulated"
        title={
          <>
            What the provider sees, <span className="text-muted-foreground">payment by payment.</span>
          </>
        }
      >
        Shopping agents are paying merchants on this provider right now. For each payment KYM screens the
        merchant, signs its grade and evaluates the basket, then lets the money move, asks the buyer or stops it.
      </PageHero>

      <div className="mt-10 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => dispatch({ type: "toggle" })}
          className="inline-flex h-9 items-center gap-2 rounded-full border bg-card px-4 text-sm font-medium outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          {s.running ? <Pause className="size-4" aria-hidden /> : <Play className="size-4" aria-hidden />}
          {s.running ? "Pause traffic" : "Resume traffic"}
        </button>
        <span className="mx-1 hidden h-5 w-px bg-border sm:block" aria-hidden />
        <span className="text-sm text-muted-foreground">Send:</span>
        {TRIGGERS.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => dispatch({ type: "send", key: t.key })}
            className="inline-flex h-9 items-center gap-2 rounded-full bg-primary px-4 text-sm font-medium text-primary-foreground outline-none hover:bg-primary/90 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <Send className="size-3.5" aria-hidden />
            {t.label}
          </button>
        ))}
        <span className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
          <Radio className={cn("size-3.5", s.running && "animate-pulse text-trusted")} aria-hidden />
          Simulated traffic. No real payments, fictional merchants.
        </span>
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Agent payments evaluated" value={String(evaluated)} />
        <Stat label="Allowed" value={String(s.totals.proceed)} grade="trusted" icon={ShieldCheck} />
        <Stat label="Buyer asked first" value={String(s.totals.ask_user)} grade="caution" icon={CircleHelp} />
        <Stat
          label="Blocked"
          value={String(s.totals.block)}
          grade="risky"
          icon={Ban}
          note={s.totals.stopped > 0 ? `${eur(s.totals.stopped)} not sent` : undefined}
        />
      </dl>

      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Card className="min-w-0 p-0">
          <div className="flex items-center justify-between gap-2 border-b px-4 py-3">
            <p className="font-medium">Agent payments</p>
            {s.pinned != null && shown?.id === s.pinned && (
              <button
                type="button"
                onClick={() => dispatch({ type: "pin", id: null })}
                className="text-xs font-medium underline underline-offset-4 outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                Follow the newest
              </button>
            )}
          </div>
          {s.events.length === 0 ? (
            <p className="px-4 py-10 text-center text-sm text-muted-foreground animate-pulse">
              Waiting for the first payment…
            </p>
          ) : (
            <ul className="divide-y" aria-live="polite">
              {s.events.map((e) => (
                <FeedRow
                  key={e.id}
                  e={e}
                  selected={shown?.id === e.id}
                  onSelect={() => dispatch({ type: "pin", id: e.id })}
                />
              ))}
            </ul>
          )}
        </Card>

        {shown ? <Detail key={shown.id} e={shown} /> : <div className="h-64 rounded-2xl border bg-card animate-pulse" />}
      </div>

      <Section
        id="watchlist"
        title="Merchants whose grade moved this week"
        lead="The console is not only a log. The same records tell the provider which merchants are changing, before a buyer is hurt."
      >
        <div className="overflow-x-auto rounded-2xl border bg-card">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead className="border-b text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-medium">Merchant</th>
                <th className="px-4 py-3 font-medium">A week ago</th>
                <th className="px-4 py-3 font-medium">Now</th>
                <th className="px-4 py-3 font-medium">Why</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {WATCHLIST.map((w) => (
                <tr key={w.merchant}>
                  <th scope="row" className="px-4 py-3 font-medium">
                    {w.merchant}
                  </th>
                  <td className="px-4 py-3">
                    <ScoreBadge score={w.from} grade={gradeOf(w.from)} />
                  </td>
                  <td className="px-4 py-3">
                    <span className="flex items-center gap-2">
                      <ScoreBadge score={w.to} grade={gradeOf(w.to)} />
                      <span className="text-xs text-muted-foreground tabular-nums">
                        {w.to > w.from ? "+" : ""}
                        {w.to - w.from}
                      </span>
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted-foreground">{w.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
    </article>
  )
}

const gradeOf = (score: number): Grade => (score >= 80 ? "trusted" : score >= 50 ? "caution" : "risky")

function Stat({
  label,
  value,
  grade,
  icon: Icon,
  note,
}: {
  label: string
  value: string
  grade?: Grade
  icon?: LucideIcon
  note?: string
}) {
  return (
    <div className="rounded-2xl border bg-card p-4">
      <dt className="flex items-center gap-1.5 text-sm text-muted-foreground">
        {Icon && grade && <Icon className={cn("size-4", GRADE_TEXT[grade])} aria-hidden />}
        {label}
      </dt>
      <dd className="mt-1 flex items-baseline gap-2">
        <span className="text-3xl font-semibold tracking-tight tabular-nums">{value}</span>
        {note && <span className="text-xs text-muted-foreground tabular-nums">{note}</span>}
      </dd>
    </div>
  )
}

function FeedRow({ e, selected, onSelect }: { e: LiveEvent; selected: boolean; onSelect: () => void }) {
  const t = TEMPLATES[e.key]
  const d = DECISION[t.decision]
  return (
    <li className="animate-in fade-in slide-in-from-top-1">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={cn(
          "flex w-full items-center gap-3 px-4 py-2.5 text-left outline-none hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50",
          selected && "bg-muted/70",
        )}
      >
        <span className="hidden w-16 shrink-0 font-mono text-xs text-muted-foreground tabular-nums sm:block">{e.time}</span>
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1.5 text-sm font-medium">
            <span className="truncate">{t.merchant}</span>
          </span>
          <span className="block truncate text-xs text-muted-foreground">
            Agent {e.agent} · {t.product}
          </span>
        </span>
        <span className="shrink-0 text-sm font-medium tabular-nums">{eur(t.amount)}</span>
        <span className="flex w-28 shrink-0 justify-end">
          {e.done ? (
            <Tag tone={d.grade}>
              <d.icon className="size-3" aria-hidden />
              {d.label}
            </Tag>
          ) : (
            <Tag>
              <LoaderCircle className="size-3 animate-spin" aria-hidden />
              Evaluating
            </Tag>
          )}
        </span>
      </button>
    </li>
  )
}

function Detail({ e }: { e: LiveEvent }) {
  const t = TEMPLATES[e.key]
  return (
    <Card className="min-w-0 animate-in fade-in">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-1.5 text-sm text-muted-foreground">
            <Bot className="size-4 text-agent" aria-hidden />
            Agent {e.agent}
            <ArrowRight className="size-3.5" aria-hidden />
            <span className="font-mono text-xs">{t.domain}</span>
          </p>
          <p className="mt-1 text-xl font-semibold tracking-tight">{t.merchant}</p>
          <p className="text-sm text-muted-foreground">
            {t.product} · <span className="font-medium text-foreground tabular-nums">{eur(t.amount)}</span> ·{" "}
            {e.time}
          </p>
        </div>
        {e.done ? (
          <span className="flex items-center gap-2">
            {t.previous != null && (
              <span className="text-xs text-muted-foreground tabular-nums">was {t.previous} a week ago</span>
            )}
            <ScoreBadge score={t.score} grade={t.grade} />
          </span>
        ) : (
          <Tag>
            <LoaderCircle className="size-3 animate-spin" aria-hidden />
            Evaluating
          </Tag>
        )}
      </div>

      <div className="mt-4 grid gap-4">
        {STAGES.map((st) => {
          const rows = t.rows.map((r, i) => ({ r, i })).filter((x) => x.r.stage === st.n)
          const started = e.revealed >= rows[0].i
          return (
            <div key={st.n} className={cn("transition-opacity", !started && "opacity-40")}>
              <p className="flex flex-wrap items-center gap-2 text-sm">
                <Tag tone="kym">
                  KYM {st.mark} {st.name}
                </Tag>
                <span className="text-xs text-muted-foreground">{st.text}</span>
              </p>
              <ul className="mt-2 grid gap-1">
                {rows.map(({ r, i }) => (
                  <RowLine key={r.label} r={r} state={i < e.revealed ? "done" : i === e.revealed && !e.done ? "running" : "pending"} />
                ))}
              </ul>
            </div>
          )
        })}
      </div>

      {e.done && <Outcome t={t} />}
    </Card>
  )
}

const ROW_ICON: Record<RowStatus, { icon: LucideIcon; cls: string }> = {
  pass: { icon: Check, cls: "text-trusted" },
  warn: { icon: TriangleAlert, cls: "text-caution" },
  fail: { icon: X, cls: "text-risky" },
}

function RowLine({ r, state }: { r: Row; state: "pending" | "running" | "done" }) {
  const { icon: Icon, cls } = ROW_ICON[r.status]
  return (
    <li className="flex items-start gap-2.5 text-sm">
      <span className="mt-0.5 grid size-4 shrink-0 place-items-center">
        {state === "done" ? (
          <Icon className={cn("size-4", cls)} aria-label={r.status} />
        ) : state === "running" ? (
          <LoaderCircle className="size-3.5 animate-spin text-muted-foreground" aria-label="checking" />
        ) : (
          <span className="size-1.5 rounded-full bg-border" aria-hidden />
        )}
      </span>
      <span className="w-32 shrink-0 font-medium sm:w-44">{r.label}</span>
      <span className={cn("min-w-0 text-muted-foreground", state !== "done" && "invisible", r.status !== "pass" && "text-foreground")}>
        {r.value}
      </span>
    </li>
  )
}

function Outcome({ t }: { t: Template }) {
  const d = DECISION[t.decision]
  const tint = { trusted: "border-trusted/30 bg-trusted/5", caution: "border-caution/40 bg-caution/8", risky: "border-risky/30 bg-risky/5", unknown: "" }[
    d.grade
  ]
  const json = JSON.stringify(
    {
      decision: t.decision,
      score: t.score,
      ...(t.previous != null ? { previous_score: t.previous } : {}),
      reason_codes: t.reasons,
      ...(t.say ? { say: t.say } : {}),
    },
    null,
    2,
  )
  return (
    <div className="mt-5 grid min-w-0 gap-3 animate-in fade-in slide-in-from-bottom-1">
      <div className={cn("rounded-xl border p-4", tint)}>
        <p className="flex items-center gap-2 font-medium">
          <d.icon className={cn("size-4", GRADE_TEXT[d.grade])} aria-hidden />
          {t.decision === "proceed"
            ? "Allowed. The money moves and KYM stays silent."
            : t.decision === "ask_user"
              ? "On hold. The agent must get a yes from the buyer."
              : `Blocked. ${eur(t.amount)} was not sent.`}
        </p>
        {t.say && (
          <p className="mt-2 flex gap-2 text-sm">
            <Bot className="mt-0.5 size-4 shrink-0 text-agent" aria-hidden />
            <span className="italic">“{t.say}”</span>
          </p>
        )}
      </div>
      <CodeBlock title="Returned to the agent" note="proposed contract" code={json} />
    </div>
  )
}
