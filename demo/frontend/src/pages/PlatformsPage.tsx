import type { ReactNode } from "react"
import {
  ArrowRight,
  BadgeCheck,
  Banknote,
  Check,
  Globe,
  History,
  Landmark,
  MessageSquare,
  PackageSearch,
  RotateCcw,
  Scale,
  Search,
  ShieldCheck,
  TrendingUp,
  Wallet,
  X,
  type LucideIcon,
} from "lucide-react"

import { Card, CodeBlock, PageHero, Section, Tag } from "@/components/Page"
import { hrefOf } from "@/lib/route"
import { cn } from "@/lib/utils"

/** How a payment provider (e.g. Stripe) runs KYM next to its checkout. */
export function PlatformsPage() {
  return (
    <article className="pb-8">
      <PageHero
        eyebrow="For platforms · payment providers such as Stripe"
        title={
          <>
            KYM inside the payment provider, <span className="text-muted-foreground">where the money moves.</span>
          </>
        }
      >
        Fraud tools protect the merchant from bad buyers. When an AI agent is the buyer, nobody protects it from
        bad merchants. KYM is that missing side, and the provider that already sees every checkout is the one
        place it can run with full data.
      </PageHero>

      <Section
        id="tiers"
        title="Two tiers, one verdict"
        lead="The public check on the first page is tier 1. It works for any shop. Tier 2 runs inside the provider and sees what a website scan never can: behaviour over time."
      >
        <div className="grid gap-4 md:grid-cols-2">
          <TierCard
            icon={Globe}
            tier="Tier 1"
            name="Public signals"
            where="Runs anywhere. This is what “Check a merchant” does."
            sees="What the merchant shows the world today."
            limit="A scan has no memory. It cannot know what the price was last week."
            items={[
              "Domain age and certificate history",
              "Lookalike names (typosquatting)",
              "VAT number on the site and in the EU registry (VIES)",
              "IBAN holder vs company name (Verification of Payee)",
              "HTTPS, Google Safe Browsing, URLhaus",
              "Reviews, return policy, payment methods, legal pages",
            ]}
          />
          <TierCard
            highlight
            icon={Landmark}
            tier="Tier 2"
            name="Provider signals"
            where="Runs inside the payment provider, next to the checkout."
            sees="What the merchant does over time, and next to its competitors."
            limit="Covers only the provider's own merchants. Everyone else stays on tier 1."
            items={[
              "Price history per product, from real checkouts and product feeds",
              "Landed price charged: item, shipping and fees",
              "Market median for the same product (same GTIN) across merchants",
              "Refund and dispute rates",
              "Changes to the payout account",
              "Order volume against the age of the merchant",
            ]}
          />
        </div>
      </Section>

      <Section
        id="flow"
        title="Where KYM sits in an agent purchase"
        lead="KYM adds no new step for the buyer. It answers at three moments that already exist in an Agentic Commerce Protocol (ACP) purchase."
      >
        <ol className="grid gap-3 lg:grid-cols-5">
          {FLOW.map((s, i) => (
            <li
              key={s.title}
              className={cn(
                "relative flex flex-col rounded-2xl border bg-card p-4",
                s.kym && "border-foreground/25 shadow-sm",
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <s.icon className="size-5 text-muted-foreground" aria-hidden />
                {s.kym ? <Tag tone="kym">KYM {s.kym}</Tag> : <Tag>{s.actor}</Tag>}
              </div>
              <p className="mt-3 font-medium">
                {i + 1}. {s.title}
              </p>
              <p className="mt-1 text-sm text-muted-foreground">{s.text}</p>
              {s.kymText && <p className="mt-3 border-t pt-3 text-sm font-medium">{s.kymText}</p>}
              {i < FLOW.length - 1 && (
                <ArrowRight
                  className="absolute top-1/2 -right-[14px] z-10 hidden size-4 -translate-y-1/2 rounded-full bg-background text-muted-foreground lg:block"
                  aria-hidden
                />
              )}
            </li>
          ))}
        </ol>
        <p className="mt-4 flex items-start gap-2 text-sm text-muted-foreground">
          <RotateCcw className="mt-0.5 size-4 shrink-0" aria-hidden />
          After the sale, refunds and disputes flow back into the merchant's score. The next agent that asks gets
          the updated answer.
        </p>
      </Section>

      <Section
        id="integration"
        title="Three integration points"
        lead="What exists today is marked as such. Everything labelled “proposed” is the KYM contract we are putting forward."
      >
        <div className="grid gap-8">
          <Integration
            n="①"
            name="Screen"
            when="Before the agent answers the buyer"
            who="The agent calls the provider, over HTTP or as an MCP tool."
            what="One call for all the merchants the agent found. It gets a grade and plain reasons for each, and drops or flags offers before the buyer ever sees them."
          >
            <CodeBlock title="POST /v1/kym/screen" note="proposed · also an MCP tool: kym.screen_merchants" code={SCREEN} />
            <p className="mt-3 flex items-start gap-2 text-sm text-muted-foreground">
              <span className="mt-1.5 size-2 shrink-0 rounded-full bg-trusted" aria-hidden />
              <span>
                <span className="font-medium text-foreground">Running in this demo today:</span>{" "}
                <a href="/agent?url=shop.example.it" className="font-mono text-xs text-foreground underline underline-offset-4">
                  GET /agent?url=&lt;merchant&gt;
                </a>{" "}
                returns the tier 1 report for one merchant, as Markdown or JSON. No key, no install. Agents find
                it through{" "}
                <a href="/llms.txt" className="font-mono text-xs text-foreground underline underline-offset-4">
                  /llms.txt
                </a>
                .
              </span>
            </p>
          </Integration>
          <Integration
            n="②"
            name="Attest"
            when="When the checkout session is created"
            who="The provider signs. The merchant only carries the result."
            what="ACP already lets both sides negotiate extensions. Ours adds one signed field to the checkout session. The agent verifies the signature against the provider's public key, so a merchant cannot write its own grade."
          >
            <CodeBlock
              title="ACP CheckoutSession"
              note="capabilities.extensions exists today · merchant_attestation is our extension"
              code={ATTEST}
            />
          </Integration>
          <Integration
            n="③"
            name="Evaluate"
            when="When the agent pays"
            who="The provider, on its own, at the last moment money can still be stopped."
            what="The agent pays with a Shared Payment Token that is already limited to one merchant and one amount. Before honouring it, the provider re-runs tier 2 on the exact basket. This is the step that catches a merchant that changed after it was screened."
          >
            <CodeBlock title="Outcome of the payment attempt" note="proposed" code={EVALUATE} />
          </Integration>
        </div>
      </Section>

      <Section
        id="data"
        title="What only the provider can see"
        lead="These are the signals behind the hardest cases. None of them is visible from outside."
      >
        <div className="overflow-x-auto rounded-2xl border bg-card">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="border-b text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-medium">Signal</th>
                <th className="px-4 py-3 font-medium">Where it comes from</th>
                <th className="px-4 py-3 font-medium">What it catches</th>
                <th className="px-4 py-3 font-medium">Why a public scan misses it</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {SIGNALS.map((s) => (
                <tr key={s.name} className="align-top">
                  <th scope="row" className="px-4 py-3 font-medium">
                    <span className="flex items-center gap-2">
                      <s.icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                      {s.name}
                    </span>
                  </th>
                  <td className="px-4 py-3 text-muted-foreground">{s.source}</td>
                  <td className="px-4 py-3">{s.catches}</td>
                  <td className="px-4 py-3 text-muted-foreground">{s.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section
        id="ladder"
        title="From score to action"
        lead="The same 0–100 score as the public check. The grade decides what the agent is allowed to do."
      >
        <div className="grid gap-4 md:grid-cols-3">
          <Rung
            grade="trusted"
            range="80–100"
            name="Trusted"
            decision="proceed"
            text="The agent offers the merchant and can pay within the buyer's mandate. KYM stays silent."
          />
          <Rung
            grade="caution"
            range="50–79"
            name="Caution"
            decision="ask the buyer"
            text="The agent may show the offer, with the reasons, and must get an explicit yes before paying."
          />
          <Rung
            grade="risky"
            range="0–49"
            name="Risky"
            decision="block"
            text="The agent does not offer the merchant. The provider does not honour an agent payment to it."
          />
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Card>
            <p className="font-medium">Critical findings cap the score</p>
            <p className="mt-1 text-sm text-muted-foreground">
              One of these is enough, whatever else looks good: on a blocklist (max 10), lookalike of a known
              brand (max 20), IBAN holder is not the company (max 25), VAT number invalid (max 30).
            </p>
          </Card>
          <Card>
            <p className="font-medium">Movement matters as much as level</p>
            <p className="mt-1 text-sm text-muted-foreground">
              A merchant that drops from Caution to Risky in a week is a different story from one that has always
              been average. Tier 2 scores the change, and the attestation carries the date it was issued, so an
              agent never relies on an old answer.
            </p>
          </Card>
        </div>
      </Section>

      <Section id="limits" title="What KYM is, and what it is not">
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <ul className="grid gap-3 text-sm">
              {IS.map((t) => (
                <li key={t} className="flex gap-2.5">
                  <Check className="mt-0.5 size-4 shrink-0 text-trusted" aria-hidden />
                  <span>{t}</span>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <ul className="grid gap-3 text-sm">
              {IS_NOT.map((t) => (
                <li key={t} className="flex gap-2.5">
                  <X className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
                  <span>{t}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <p className="mt-8 text-center">
          <a
            href={hrefOf("agents")}
            className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground outline-none hover:bg-primary/90 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            See it from the agent's side
            <ArrowRight className="size-4" aria-hidden />
          </a>
          <a
            href={hrefOf("live")}
            className="ml-3 inline-flex items-center gap-2 rounded-full border bg-card px-5 py-2.5 text-sm font-medium outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Watch it run
            <ArrowRight className="size-4" aria-hidden />
          </a>
        </p>
      </Section>
    </article>
  )
}

function TierCard({
  icon: Icon,
  tier,
  name,
  where,
  sees,
  limit,
  items,
  highlight,
}: {
  icon: LucideIcon
  tier: string
  name: string
  where: string
  sees: string
  limit: string
  items: string[]
  highlight?: boolean
}) {
  return (
    <Card className={cn(highlight && "border-foreground/25 shadow-sm")}>
      <div className="flex items-center gap-3">
        <span className="grid size-10 place-items-center rounded-xl bg-muted">
          <Icon className="size-5" aria-hidden />
        </span>
        <div>
          <p className="text-xs font-medium text-muted-foreground">{tier}</p>
          <p className="text-lg font-semibold tracking-tight">{name}</p>
        </div>
      </div>
      <p className="mt-3 text-sm text-muted-foreground">{where}</p>
      <ul className="mt-4 grid gap-2 text-sm">
        {items.map((t) => (
          <li key={t} className="flex gap-2.5">
            <Check className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
            <span>{t}</span>
          </li>
        ))}
      </ul>
      <dl className="mt-5 grid gap-2 border-t pt-4 text-sm">
        <div className="flex gap-2">
          <dt className="w-12 shrink-0 font-medium">Sees</dt>
          <dd className="text-muted-foreground">{sees}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="w-12 shrink-0 font-medium">Limit</dt>
          <dd className="text-muted-foreground">{limit}</dd>
        </div>
      </dl>
    </Card>
  )
}

function Integration({
  n,
  name,
  when,
  who,
  what,
  children,
}: {
  n: string
  name: string
  when: string
  who: string
  what: string
  children: ReactNode
}) {
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div>
        <div className="flex items-center gap-2">
          <Tag tone="kym">KYM {n}</Tag>
          <span className="text-xs text-muted-foreground">{when}</span>
        </div>
        <h3 className="mt-2 text-xl font-semibold tracking-tight">{name}</h3>
        <p className="mt-2 text-sm">{what}</p>
        <p className="mt-2 text-sm text-muted-foreground">{who}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </div>
  )
}

function Rung({
  grade,
  range,
  name,
  decision,
  text,
}: {
  grade: "trusted" | "caution" | "risky"
  range: string
  name: string
  decision: string
  text: string
}) {
  const bar = { trusted: "bg-trusted", caution: "bg-caution", risky: "bg-risky" }[grade]
  return (
    <Card className="relative overflow-hidden pt-6">
      <span className={cn("absolute inset-x-0 top-0 h-1.5", bar)} aria-hidden />
      <p className="text-sm text-muted-foreground tabular-nums">{range}</p>
      <p className="text-xl font-semibold tracking-tight">{name}</p>
      <p className="mt-2 font-mono text-xs">decision: {decision}</p>
      <p className="mt-2 text-sm text-muted-foreground">{text}</p>
    </Card>
  )
}

const FLOW: {
  title: string
  text: string
  actor: string
  icon: LucideIcon
  kym?: string
  kymText?: string
}[] = [
  {
    title: "The buyer asks",
    text: "“Buy me these headphones, cheapest, delivered.” The buyer sets a budget and limits once.",
    actor: "Buyer",
    icon: MessageSquare,
  },
  {
    title: "The agent finds offers",
    text: "From ACP product feeds, other catalogues and the open web.",
    actor: "Agent",
    icon: Search,
    kym: "①",
    kymText: "Screen: grade every merchant before answering.",
  },
  {
    title: "Checkout session",
    text: "Agent and merchant agree on items, shipping and total over ACP.",
    actor: "Merchant",
    icon: PackageSearch,
    kym: "②",
    kymText: "Attest: a signed grade travels inside the session.",
  },
  {
    title: "Payment",
    text: "The agent presents a Shared Payment Token limited to this merchant and amount.",
    actor: "Provider",
    icon: Wallet,
    kym: "③",
    kymText: "Evaluate: allow, ask the buyer, or block.",
  },
  {
    title: "The agent reports back",
    text: "Paid and why it chose this shop, or stopped and why.",
    actor: "Agent",
    icon: BadgeCheck,
  },
]

const SIGNALS: { name: string; source: string; catches: string; why: string; icon: LucideIcon }[] = [
  {
    name: "Price history",
    source: "Every completed checkout and every product feed update, per merchant and product.",
    catches: "A shop that slashes prices overnight to collect orders it will never ship.",
    why: "A scan sees one price, today. A shop can also show different prices to different visitors.",
    icon: History,
  },
  {
    name: "Landed price vs market",
    source: "Item, shipping and fees actually charged, compared across merchants selling the same GTIN.",
    catches: "Too-good-to-be-true offers and shipping costs that appear at the last step.",
    why: "Web prices are advertised, not charged, and rarely matched to the exact same product.",
    icon: Scale,
  },
  {
    name: "Refunds and disputes",
    source: "Refund ratio and “item not received” disputes.",
    catches: "Non-delivery, weeks before public reviews catch up.",
    why: "Private to the provider and the card networks.",
    icon: RotateCcw,
  },
  {
    name: "Payout account changes",
    source: "The bank account where the merchant receives its money.",
    catches: "An account takeover, or an owner preparing to disappear.",
    why: "Never public.",
    icon: Banknote,
  },
  {
    name: "Order velocity",
    source: "Order count and value against the merchant's age.",
    catches: "A young shop suddenly taking ten times its usual orders.",
    why: "Only the party processing the payments can count them.",
    icon: TrendingUp,
  },
  {
    name: "Onboarding record",
    source: "The legal entity and owners verified when the merchant signed up (KYB).",
    catches: "A storefront name that has nothing to do with the company behind it.",
    why: "The site says what it wants. The provider knows who it pays.",
    icon: ShieldCheck,
  },
]

const IS = [
  "A continuous check on behaviour. Onboarding (KYB) verifies who a merchant is on day one. KYM watches what it does on day one hundred.",
  "Readable by the buyer's agent. Today the provider's risk knowledge stays inside the provider.",
  "Explainable. Every grade comes with the checks behind it, in plain words the agent can repeat to the buyer.",
  "Signed. The agent verifies the provider's signature, so the merchant cannot edit its own grade.",
]

const IS_NOT = [
  "Not a replacement for KYB, card-network rules or the provider's own fraud tools. It reuses their data for a new reader: the agent.",
  "Not a view of the whole web. Tier 2 covers the provider's merchants. Any other shop gets tier 1.",
  "Not a verdict. A score is a signal. Merchants see the reason codes and need a way to answer them, for example by declaring a clearance sale in advance.",
  "Not a data leak. The agent receives a grade and reasons, never a merchant's sales or bank details.",
]

const SCREEN = `// request
{
  "product": { "gtin": "4548736169647" },
  "merchants": ["cortedigitale.it", "nordlys-tech.eu", "sonorashop.it"]
}

// response
{
  "results": [
    { "domain": "cortedigitale.it", "tier": 2, "score": 92, "grade": "trusted",
      "decision": "proceed", "flags": [] },
    { "domain": "nordlys-tech.eu",  "tier": 2, "score": 89, "grade": "trusted",
      "decision": "proceed", "flags": [] },
    { "domain": "sonorashop.it",    "tier": 2, "score": 61, "grade": "caution",
      "decision": "ask_user",
      "flags": [{
        "code": "landed_price_below_market",
        "detail": "229.00 EUR delivered, 43% below the median of 4 other sellers",
        "say": "This price is far below every other seller of the same model."
      }] }
  ]
}`

const ATTEST = `{
  "id": "cs_test_a1b2c3",
  "status": "ready_for_payment",
  "capabilities": {
    "extensions": ["com.github.jacopobellosi.kym"]
  },
  "totals": [{ "type": "total", "amount": 39590 }],

  "merchant_attestation": {
    "payload": {
      "type": "kym_attestation/v1",
      "issuer": "the payment provider",
      "issued": "2026-12-05",
      "merchant_id": "acct_test_nordlys",
      "domain": "nordlys-tech.eu",
      "score": 89,
      "grade": "trusted",
      "decision": "proceed",
      "checks": [
        { "label": "vat_registry", "ok": true },
        { "label": "payee_name_match", "ok": true },
        { "label": "price_history", "ok": true }
      ]
    },
    "signature": "base64(Ed25519 by the provider)"
  }
}`

const EVALUATE = `{
  "payment": "declined",
  "kym": {
    "decision": "block",
    "score": 24,
    "previous_score": 64,
    "reason_codes": [
      "price_drop_unexplained",
      "payout_account_changed",
      "order_velocity"
    ],
    "say": "This shop changed its prices and its bank account this week."
  }
}

// decision "proceed"   the token is honoured, money moves
// decision "ask_user"  the agent must get an explicit yes from the buyer first
// decision "block"     the token is not honoured, no money moves`
