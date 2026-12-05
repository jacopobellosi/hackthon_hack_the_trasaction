import type { Category, Grade } from "@/lib/types"

/**
 * Illustrative data for the "Agent use cases" page.
 * Every merchant, price and score here is fictional (hackathon rule: test data only).
 */

// ── Protocols ────────────────────────────────────────────────────────────────

export interface Protocol {
  name: string
  full: string
  by: string
  does: string
  verifies: string
}

export const PROTOCOLS: Protocol[] = [
  {
    name: "ACP",
    full: "Agentic Commerce Protocol",
    by: "OpenAI and Stripe, 2025",
    does: "Product feeds, checkout sessions and delegated payment between an agent and a merchant. Payment uses a Shared Payment Token limited to one merchant and one amount.",
    verifies: "The order and the payment credential.",
  },
  {
    name: "UCP",
    full: "Universal Commerce Protocol",
    by: "Google with retail partners, 2026",
    does: "A common language for catalogue, checkout and order status, so any agent can shop at any participating merchant.",
    verifies: "What each side is able to do.",
  },
  {
    name: "AP2",
    full: "Agent Payments Protocol",
    by: "Google with 60+ partners, 2025",
    does: "Signed mandates for the buyer's intent, the cart and the payment.",
    verifies: "That the buyer really authorised this purchase.",
  },
  {
    name: "Visa",
    full: "Intelligent Commerce and Trusted Agent Protocol",
    by: "Visa, 2025 (TAP with Cloudflare)",
    does: "Tokenised cards for agents with spending limits. Signed requests let a merchant recognise a legitimate agent.",
    verifies: "The agent, to the merchant.",
  },
  {
    name: "Mastercard",
    full: "Agent Pay",
    by: "Mastercard, 2025",
    does: "Agentic Tokens and registered agents, with the buyer's consent attached to each payment.",
    verifies: "The agent and the buyer's consent.",
  },
  {
    name: "x402",
    full: "HTTP 402 payments",
    by: "Coinbase, 2025",
    does: "Lets an agent pay for an API call or a piece of content inside the HTTP request.",
    verifies: "That the payment was made.",
  },
  {
    name: "MCP · A2A",
    full: "Model Context Protocol · Agent2Agent",
    by: "Anthropic · Google",
    does: "How agents call tools and talk to each other. The plumbing the others build on.",
    verifies: "Nothing about the merchant.",
  },
]

// ── The loop ─────────────────────────────────────────────────────────────────

export interface LoopStep {
  title: string
  text: string
  via: string
  kym?: boolean
}

export const LOOP: LoopStep[] = [
  { title: "Understand", text: "The buyer says what they want, once, with a budget.", via: "AP2 intent mandate" },
  { title: "Search", text: "The agent collects offers for the exact product.", via: "ACP feeds · UCP · web" },
  { title: "Screen", text: "It asks KYM about every merchant it found.", via: "KYM ①", kym: true },
  { title: "Answer", text: "It recommends, and says what it left out and why.", via: "to the buyer" },
  { title: "Checkout", text: "It opens the session and verifies the signed grade.", via: "ACP · KYM ②", kym: true },
  { title: "Pay", text: "The provider re-checks before money moves.", via: "Payment token · KYM ③", kym: true },
]

// ── Flag catalogue ───────────────────────────────────────────────────────────

export interface Flag {
  id: string
  name: string
  category: Category
  tier: 1 | 2
  why: string
  examples: [string, string, string]
  says: string
  effect?: string
}

export const FLAGS: Flag[] = [
  {
    id: "domain_age",
    name: "Domain created recently",
    category: "domain",
    tier: 1,
    why: "A shop that did not exist last month has no track record to lose.",
    examples: [
      "Registered 9 days ago and already selling 900 € phones",
      "Registered five weeks before Black Friday, paid for one year only",
      "A three-year-old domain whose first certificate is two weeks old: bought expired",
    ],
    says: "This shop's website is 9 days old.",
  },
  {
    id: "typosquatting",
    name: "Suspicious name",
    category: "domain",
    tier: 1,
    why: "A name built to be mistaken for a brand the buyer already trusts.",
    examples: [
      "nintendo-store-outlet.shop: a brand plus “outlet” on a cheap extension",
      "A known shop's name with “rn” in place of “m”",
      "The real name with “-saldi” or “-official” added",
    ],
    says: "The name imitates a well-known brand, but it is not that brand's site.",
    effect: "Caps the score at 20",
  },
  {
    id: "piva_presence",
    name: "VAT number missing on the site",
    category: "identity",
    tier: 1,
    why: "Every Italian business site must show its P.IVA. No number, nobody to hold responsible.",
    examples: [
      "No P.IVA anywhere on the site",
      "A number that fails the checksum",
      "A number shown only inside an image, so it cannot be searched",
    ],
    says: "The site does not say which company runs it.",
  },
  {
    id: "vies_lookup",
    name: "VAT number does not match the registry",
    category: "identity",
    tier: 1,
    why: "The EU registry (VIES) says who really owns the number.",
    examples: [
      "The number is not in the registry",
      "Valid, but it belongs to a company with a different name",
      "Valid, but registered in another country than the address on the site",
    ],
    says: "The VAT number on the site belongs to a different company.",
    effect: "Invalid number caps the score at 30",
  },
  {
    id: "payee_verification",
    name: "Bank account is not the company's",
    category: "payments",
    tier: 1,
    why: "Money should go to the business that sells, checked with Verification of Payee.",
    examples: [
      "The IBAN belongs to a private person",
      "The holder is a company with a different name",
      "An Italian shop asking for payment to an account abroad, with no explanation",
    ],
    says: "The bank account belongs to a private person, not to the shop.",
    effect: "Caps the score at 25",
  },
  {
    id: "payment_methods",
    name: "Only irreversible payments",
    category: "payments",
    tier: 1,
    why: "Cards and wallets give the buyer a way back. Transfers, crypto and gift cards do not.",
    examples: [
      "Bank transfer only",
      "Crypto or gift cards only",
      "Card logos in the footer, but the checkout offers only a transfer",
    ],
    says: "You could only pay in a way that cannot be reversed.",
  },
  {
    id: "tls_security",
    name: "Weak HTTPS",
    category: "domain",
    tier: 1,
    why: "The basics of a site that handles card data.",
    examples: [
      "The payment page is not on HTTPS",
      "Certificate expired or issued for another domain",
      "A “historic” brand whose first certificate is two days old",
    ],
    says: "The site does not protect the payment page properly.",
  },
  {
    id: "blocklists",
    name: "On a blocklist",
    category: "reputation",
    tier: 1,
    why: "Google Safe Browsing and URLhaus already list it as dangerous.",
    examples: [
      "Listed as phishing by Google Safe Browsing",
      "The domain has served malware (URLhaus)",
      "The checkout loads a script from a listed host",
    ],
    says: "This site is on a phishing blocklist. I will not open a checkout there.",
    effect: "Caps the score at 10",
  },
  {
    id: "online_reputation",
    name: "Bad or fake reputation",
    category: "reputation",
    tier: 1,
    why: "What other buyers report, outside the shop's own pages.",
    examples: [
      "No reviews anywhere except on the shop itself",
      "14 five-star reviews, all written in the same week",
      "Forum threads saying: paid, never delivered",
    ],
    says: "Every review of this shop appeared in the same week.",
  },
  {
    id: "return_policy",
    name: "Unfair return policy",
    category: "content",
    tier: 1,
    why: "EU buyers have 14 days to change their mind. A shop that denies it is telling you something.",
    examples: [
      "7 days to return instead of 14",
      "25% restocking fee on unopened goods",
      "Returns go to a PO box in another country",
    ],
    says: "Returns are limited to 7 days with a 25% fee. The law gives you 14 days.",
  },
  {
    id: "site_content_audit",
    name: "Missing legal info and pressure tricks",
    category: "content",
    tier: 1,
    why: "Honest shops say who they are and do not rush you.",
    examples: [
      "A countdown that restarts when the page is reloaded",
      "“Only 2 left” on every single product",
      "No company name, address or contact in the legal pages",
    ],
    says: "The site pushes you to buy fast and does not say who is selling.",
  },
  {
    id: "marketplace_seller",
    name: "Unknown seller on a marketplace",
    category: "identity",
    tier: 1,
    why: "The marketplace is trustworthy. The third party selling on it may not be.",
    examples: [
      "Seller account opened this month",
      "Seller name differs from the company on the invoice",
      "Ships from a different country than the one declared",
    ],
    says: "The item is sold by a third party that opened its account this month.",
  },
  {
    id: "landed_price",
    name: "Price far from the market",
    category: "content",
    tier: 2,
    why: "Same product, same delivery, very different total. Either it is not the same product, or it will not arrive.",
    examples: [
      "Same GTIN, 43% below the median of four other sellers",
      "Normal item price, 49 € shipping added at the last step",
      "The feed says 349 €, the checkout session says 389 €",
    ],
    says: "This price is far below every other seller of the exact same model.",
  },
  {
    id: "price_history",
    name: "Abrupt price change",
    category: "content",
    tier: 2,
    why: "A sudden deep cut with no sale to explain it is how a shop collects orders before it vanishes.",
    examples: [
      "118 of 131 products cut by about 40% overnight, no promotion declared",
      "A deep discount the week after Black Friday, while competitors went back to normal",
      "The price in the session is 30% above the feed from an hour earlier",
    ],
    says: "This shop cut almost all its prices by 40% this week, and nobody else did.",
  },
  {
    id: "payout_change",
    name: "Payout account changed",
    category: "payments",
    tier: 2,
    why: "A new destination for the money, right when something else looks odd.",
    examples: [
      "Payout IBAN replaced three days ago",
      "Payouts moved to another country",
      "Payouts switched from weekly to instant",
    ],
    says: "The shop just changed the bank account where it receives payments.",
  },
  {
    id: "disputes",
    name: "Refunds and disputes rising",
    category: "reputation",
    tier: 2,
    why: "Buyers telling their bank the goods never came, before any review is written.",
    examples: [
      "“Item not received” disputes from 0.2% to 6% in two weeks",
      "Refund requests left unanswered for ten days",
      "Disputes concentrated on one product",
    ],
    says: "A growing share of this shop's recent buyers asked for their money back.",
  },
  {
    id: "order_velocity",
    name: "Orders growing too fast",
    category: "payments",
    tier: 2,
    why: "Volume that a shop of this age and size cannot plausibly ship.",
    examples: [
      "Nine times the usual orders in four days, for a five-month-old shop",
      "First hundred orders are all expensive electronics",
      "A spike with no season or campaign behind it",
    ],
    says: "It is taking far more orders than a shop this young normally handles.",
  },
]

// ── Scenarios ────────────────────────────────────────────────────────────────

export type Decision = "proceed" | "ask_user" | "block"

export interface Offer {
  merchant: string
  domain: string
  price: number
  shipping: number
  delivery: string
  score: number
  grade: Grade
  decision: Decision
  flags: { id: string; text: string }[]
  /** Picked by the agent. */
  chosen?: boolean
}

export interface TraceStep {
  via: string
  text: string
  kym?: boolean
}

export interface Scenario {
  id: string
  tab: string
  title: string
  outcome: Decision
  /** Which tier makes this case possible. */
  tier: 1 | 2
  summary: string
  user: string
  product: string
  trace: TraceStep[]
  offers: Offer[]
  agent: string[]
  without: string
  atPayment: string
  /** Shown only for the price-history case. */
  history?: boolean
  whyProvider?: string[]
}

export const SCENARIOS: Scenario[] = [
  {
    id: "new-lookalike",
    tab: "New shop, famous name",
    title: "A brand-new shop with a famous name",
    outcome: "block",
    tier: 1,
    summary:
      "The cheapest offer comes from a site that is 9 days old, imitates a brand and wants a bank transfer to a private person.",
    user: "Find me a Nintendo Switch 2, new, cheapest you can get delivered this week.",
    product: "Nintendo Switch 2 console",
    trace: [
      { via: "ACP feeds · web", text: "3 offers for the same console" },
      { via: "KYM ① screen", text: "3 merchants graded: 2 trusted, 1 risky", kym: true },
      { via: "Agent", text: "Risky offer removed before answering" },
    ],
    offers: [
      {
        merchant: "Corte Digitale",
        domain: "cortedigitale.it",
        price: 469,
        shipping: 0,
        delivery: "Thursday",
        score: 91,
        grade: "trusted",
        decision: "proceed",
        flags: [],
        chosen: true,
      },
      {
        merchant: "Bit & Bottega",
        domain: "bitbottega.it",
        price: 474.9,
        shipping: 4.9,
        delivery: "Friday",
        score: 88,
        grade: "trusted",
        decision: "proceed",
        flags: [],
      },
      {
        merchant: "Nintendo Store Outlet",
        domain: "nintendo-store-outlet.shop",
        price: 329,
        shipping: 0,
        delivery: "“24 hours”",
        score: 12,
        grade: "risky",
        decision: "block",
        flags: [
          { id: "domain_age", text: "Domain registered 9 days ago" },
          { id: "typosquatting", text: "Name imitates nintendo.com" },
          { id: "piva_presence", text: "No VAT number on the site" },
          { id: "payee_verification", text: "IBAN belongs to a private person" },
          { id: "payment_methods", text: "Bank transfer only" },
        ],
      },
    ],
    agent: [
      "I found the Switch 2 at three shops. I recommend Corte Digitale: 469.00 € with free delivery on Thursday.",
      "I left out a cheaper offer, 329 € at nintendo-store-outlet.shop. The site was registered 9 days ago, its name imitates Nintendo's, it shows no VAT number, and the bank account it asks you to pay belongs to a private person.",
      "Shall I buy from Corte Digitale?",
    ],
    without:
      "The agent sorts by price and sends 329 € by bank transfer to a private account. A transfer cannot be reversed.",
    atPayment: "Not reached. The agent never opens a checkout with a risky merchant.",
  },
  {
    id: "paperwork",
    tab: "Papers don't add up",
    title: "A real shop whose papers do not add up",
    outcome: "ask_user",
    tier: 1,
    summary:
      "Nothing proves fraud, but the VAT number, the return terms and the reviews all point the same way. The agent asks before paying.",
    user: "I need a Dyson V15 Detect by Friday. Budget 600 €.",
    product: "Dyson V15 Detect vacuum cleaner",
    trace: [
      { via: "ACP feeds · web", text: "3 offers within budget" },
      { via: "KYM ① screen", text: "2 trusted, 1 caution", kym: true },
      { via: "Agent", text: "Caution offer shown with its reasons" },
    ],
    offers: [
      {
        merchant: "Bit & Bottega",
        domain: "bitbottega.it",
        price: 599,
        shipping: 0,
        delivery: "Friday",
        score: 90,
        grade: "trusted",
        decision: "proceed",
        flags: [],
        chosen: true,
      },
      {
        merchant: "Casa Faro",
        domain: "casafaro.it",
        price: 579,
        shipping: 0,
        delivery: "Monday",
        score: 86,
        grade: "trusted",
        decision: "proceed",
        flags: [],
      },
      {
        merchant: "Aspira Outlet",
        domain: "aspiraoutlet.com",
        price: 529,
        shipping: 9.9,
        delivery: "Thursday",
        score: 58,
        grade: "caution",
        decision: "ask_user",
        flags: [
          { id: "vies_lookup", text: "VAT number belongs to “Rivoli Trading SRL”" },
          { id: "return_policy", text: "7-day returns, 25% restocking fee" },
          { id: "online_reputation", text: "All 14 reviews written in one week" },
          { id: "site_content_audit", text: "Countdown restarts on reload" },
        ],
      },
    ],
    agent: [
      "Two safe options. Bit & Bottega has it at 599.00 € and delivers Friday. Casa Faro is 579.00 € but arrives Monday, too late for you.",
      "There is a cheaper one, Aspira Outlet at 538.90 € delivered Thursday, and I want your OK before using it. The VAT number on the site belongs to a different company, returns are limited to 7 days with a 25% fee where the law gives you 14, and all its 14 reviews were written in the same week.",
      "My advice is Bit & Bottega. Shall I go ahead?",
    ],
    without: "The agent picks the cheapest offer that meets the deadline: Aspira Outlet. The buyer never hears about the fine print.",
    atPayment:
      "If the buyer insists on Aspira Outlet, the agent pays by card only, and the buyer's explicit yes is recorded with the payment.",
  },
  {
    id: "blocklist",
    tab: "On a blocklist",
    title: "A site that security lists already know",
    outcome: "block",
    tier: 1,
    summary: "One critical finding is enough. The agent refuses, even if the buyer insists.",
    user: "Order the Lego Millennium Falcon, the big one. Best price.",
    product: "Lego Star Wars Millennium Falcon 75192",
    trace: [
      { via: "ACP feeds · web", text: "3 offers" },
      { via: "KYM ① screen", text: "2 trusted, 1 risky (critical finding)", kym: true },
      { via: "Agent", text: "Blocked offer removed, report kept" },
    ],
    offers: [
      {
        merchant: "Piazza dei Mattoni",
        domain: "piazzamattoni.it",
        price: 799.99,
        shipping: 0,
        delivery: "3 days",
        score: 93,
        grade: "trusted",
        decision: "proceed",
        flags: [],
        chosen: true,
      },
      {
        merchant: "Corte Digitale",
        domain: "cortedigitale.it",
        price: 829,
        shipping: 0,
        delivery: "2 days",
        score: 91,
        grade: "trusted",
        decision: "proceed",
        flags: [],
      },
      {
        merchant: "BrickDeal EU",
        domain: "brickdeal-eu.top",
        price: 449,
        shipping: 0,
        delivery: "not stated",
        score: 6,
        grade: "risky",
        decision: "block",
        flags: [
          { id: "blocklists", text: "Google Safe Browsing: phishing" },
          { id: "tls_security", text: "Certificate issued 2 days ago" },
          { id: "payment_methods", text: "Crypto or gift cards only" },
          { id: "site_content_audit", text: "No company name or address" },
        ],
      },
    ],
    agent: [
      "Best price from a shop I trust: Piazza dei Mattoni, 799.99 € with free delivery in 3 days.",
      "I removed one result completely. brickdeal-eu.top lists the set at 449 €, but the site is on Google's phishing list and only accepts crypto or gift cards. I will not open a checkout there. I can show you the report if you want to see it.",
      "Do you want me to order from Piazza dei Mattoni?",
    ],
    without: "449 € against 800 € looks like the deal of the year. The agent opens the page and hands over payment details to a phishing site.",
    atPayment: "Not reached. A blocklisted site can never score above 10.",
  },
  {
    id: "off-market",
    tab: "Price far from market",
    title: "Every merchant is legitimate. One price is not.",
    outcome: "ask_user",
    tier: 2,
    summary:
      "All five shops pass every identity check. One sells the same product, with the same delivery, 43% below everyone else.",
    user: "Buy the Sony WH-1000XM6 headphones in black. Cheapest, delivered.",
    product: "Sony WH-1000XM6, black · same GTIN at all five shops",
    trace: [
      { via: "ACP feeds", text: "5 offers matched on GTIN, not on the title" },
      { via: "KYM ① screen", text: "5 of 5 merchants pass identity checks", kym: true },
      { via: "KYM tier 2", text: "Landed price compared: 1 offer is 43% below the median", kym: true },
      { via: "Agent", text: "Recommends the best normal price, explains the outlier" },
    ],
    offers: [
      {
        merchant: "Nordlys Tech",
        domain: "nordlys-tech.eu",
        price: 389,
        shipping: 6.9,
        delivery: "2 days",
        score: 89,
        grade: "trusted",
        decision: "proceed",
        flags: [],
        chosen: true,
      },
      {
        merchant: "Corte Digitale",
        domain: "cortedigitale.it",
        price: 399,
        shipping: 0,
        delivery: "2 days",
        score: 92,
        grade: "trusted",
        decision: "proceed",
        flags: [],
      },
      {
        merchant: "Bit & Bottega",
        domain: "bitbottega.it",
        price: 394.9,
        shipping: 4.9,
        delivery: "3 days",
        score: 88,
        grade: "trusted",
        decision: "proceed",
        flags: [],
      },
      {
        merchant: "Piazza Hi-Fi",
        domain: "piazzahifi.it",
        price: 409,
        shipping: 0,
        delivery: "1 day",
        score: 90,
        grade: "trusted",
        decision: "proceed",
        flags: [],
      },
      {
        merchant: "Sonora Shop",
        domain: "sonorashop.it",
        price: 229,
        shipping: 0,
        delivery: "2 days",
        score: 61,
        grade: "caution",
        decision: "ask_user",
        flags: [
          { id: "landed_price", text: "229 € delivered: 43% below the median of the other four (399.40 €)" },
          { id: "landed_price", text: "No promotion declared in the feed, no seasonal sale running" },
        ],
      },
    ],
    agent: [
      "The best real price is Nordlys Tech: 395.90 € delivered in 2 days.",
      "There is also an offer at 229 € from Sonora Shop. The shop itself checks out, but that price is 43% below every other seller of the exact same model, and no sale is declared. A gap this large usually means a grey import, a counterfeit, or a total that changes at checkout.",
      "I would pay the extra 166.90 € for Nordlys. If you prefer the 229 € offer, I will use only a card payment and I will stop if the total at checkout is not exactly 229 €.",
    ],
    without:
      "Five verified shops, one clear winner on price. The agent buys at 229 € without a word, because nothing about the merchant looks wrong.",
    atPayment:
      "If the buyer says yes, KYM compares the checkout total with the advertised price. Any difference stops the payment.",
    whyProvider: [
      "Matching by GTIN comes from the product feeds, so the comparison is on the same product and not on similar titles.",
      "The landed price is what was charged, shipping and fees included, not what a web page advertises.",
      "From the outside the same check is possible but rougher: it relies on prices found on the web.",
    ],
  },
  {
    id: "bust-out",
    tab: "Abrupt price change",
    title: "A clean young shop changes overnight",
    outcome: "block",
    tier: 2,
    summary:
      "Five months of normal behaviour, then a 41% cut on almost everything, outside any sale, with a new payout account. The grade moves from Caution to Risky.",
    user: "Buy an iPad Air 11-inch, 128 GB. Cheapest offer from a shop you trust.",
    product: "Apple iPad Air 11-inch (M3), 128 GB",
    trace: [
      { via: "ACP feeds", text: "3 offers matched on GTIN" },
      { via: "KYM ① screen", text: "Identity checks pass for all 3 merchants", kym: true },
      { via: "KYM tier 2", text: "Lumera Store: score 64 → 24 in five days", kym: true },
      { via: "Agent", text: "Lumera Store removed, safe offer recommended" },
    ],
    offers: [
      {
        merchant: "Corte Digitale",
        domain: "cortedigitale.it",
        price: 645,
        shipping: 0,
        delivery: "2 days",
        score: 92,
        grade: "trusted",
        decision: "proceed",
        flags: [],
        chosen: true,
      },
      {
        merchant: "Nordlys Tech",
        domain: "nordlys-tech.eu",
        price: 649,
        shipping: 6.9,
        delivery: "2 days",
        score: 89,
        grade: "trusted",
        decision: "proceed",
        flags: [],
      },
      {
        merchant: "Lumera Store",
        domain: "lumerastore.it",
        price: 379,
        shipping: 0,
        delivery: "3 days",
        score: 24,
        grade: "risky",
        decision: "block",
        flags: [
          { id: "price_history", text: "118 of 131 products cut by about 41% on 1 December" },
          { id: "price_history", text: "Black Friday ended on 30 November. Competitors moved 0–3%" },
          { id: "payout_change", text: "Payout account replaced on 2 December" },
          { id: "order_velocity", text: "9 times the usual orders in four days" },
          { id: "domain_age", text: "Domain is 5 months old" },
        ],
      },
    ],
    agent: [
      "I recommend Corte Digitale: 645.00 € with free delivery in 2 days.",
      "Lumera Store lists the same iPad at 379 €, and I would not buy there today. Until last week it was a normal young shop. On 1 December it cut prices by about 41% on almost its whole catalogue, while every competitor went back to normal after Black Friday, and the next day it changed the bank account where it receives money.",
      "That is what a shop does shortly before it stops shipping. The payment provider is not accepting agent payments to it until it has been reviewed.",
    ],
    without:
      "A scan of Lumera Store today finds a valid VAT number, a matching bank account and good reviews. The agent sees a verified shop with the best price and buys.",
    atPayment:
      "Blocked. Even an agent that skipped the screening cannot pay: the provider does not honour the payment token for this merchant.",
    history: true,
    whyProvider: [
      "A price history needs someone who was there every day. The provider records each checkout and each feed update. A scan starts from zero every time.",
      "“Outside any sale” needs the rest of the market. The provider sees the same product at every other merchant, on the same days.",
      "The payout account and the order count are never public. They are what turns a strange discount into a clear pattern.",
    ],
  },
]

// ── Price history for the last scenario ──────────────────────────────────────

export interface PricePoint {
  /** Days since the first day of the series. */
  day: number
  date: string
  merchant: number
  market: number
}

/** Daily prices, 8 Aug → 5 Dec 2026 (120 days). Deterministic, no randomness. */
export const PRICE_HISTORY: PricePoint[] = (() => {
  const start = Date.UTC(2026, 7, 8)
  const out: PricePoint[] = []
  for (let d = 0; d < 120; d++) {
    const t = new Date(start + d * 86_400_000)
    const m = t.getUTCMonth()
    const dd = t.getUTCDate()
    const blackFriday = m === 10 && dd >= 23 && dd <= 30
    const afterCut = m === 11
    // Small, regular wobble so the lines do not look drawn with a ruler.
    const wobble = Math.round(Math.sin(d / 5) * 3 + Math.sin(d / 11) * 2)
    const market = blackFriday ? 589 + wobble : 649 + wobble
    const merchant = afterCut ? 379 : blackFriday ? 569 + wobble : 639 + Math.round(Math.sin(d / 7) * 3)
    out.push({
      day: d,
      date: t.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }),
      merchant,
      market,
    })
  }
  return out
})()

export const SCORE_HISTORY: { label: string; score: number; grade: Grade; note: string }[] = [
  { label: "Aug–Nov", score: 64, grade: "caution", note: "Young shop, clean record. Identity checks pass." },
  { label: "1 Dec", score: 41, grade: "risky", note: "Prices cut 41% outside any sale." },
  { label: "2 Dec", score: 29, grade: "risky", note: "Payout account replaced." },
  { label: "5 Dec", score: 24, grade: "risky", note: "Orders at 9 times the usual level." },
]
