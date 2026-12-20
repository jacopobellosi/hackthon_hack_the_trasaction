<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
    <img src="docs/assets/logo-light.svg" alt="KYM" width="300">
  </picture>
</p>

<p align="center">
  <b>Know Your Merchant</b> · agents shop and pay for us, KYM checks who gets the money
</p>

<p align="center">
  <a href="#-the-problem">The problem</a> ·
  <a href="#-how-kym-works">How KYM works</a> ·
  <a href="#-the-demo">The demo</a> ·
  <a href="#-run-it">Run it</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/React-19-1e9e5a?labelColor=3a3f4b&logo=react&logoColor=white" alt="React">
  <img src="https://img.shields.io/badge/TypeScript-strict-1e9e5a?labelColor=3a3f4b&logo=typescript&logoColor=white" alt="TypeScript">
  <img src="https://img.shields.io/badge/Vite-8-1e9e5a?labelColor=3a3f4b&logo=vite&logoColor=white" alt="Vite">
  <img src="https://img.shields.io/badge/Tailwind_CSS-4-1e9e5a?labelColor=3a3f4b&logo=tailwindcss&logoColor=white" alt="Tailwind CSS">
  <img src="https://img.shields.io/badge/Python-3.13-1e9e5a?labelColor=3a3f4b&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-SSE-1e9e5a?labelColor=3a3f4b&logo=fastapi&logoColor=white" alt="FastAPI">
  <br>
  <img src="https://img.shields.io/badge/OpenRouter-free_models-1e9e5a?labelColor=3a3f4b&logo=openrouter&logoColor=white" alt="OpenRouter">
  <img src="https://img.shields.io/badge/Tavily-web_search-1e9e5a?labelColor=3a3f4b" alt="Tavily">
  <img src="https://img.shields.io/badge/Open_Bank_Project-sandbox-1e9e5a?labelColor=3a3f4b" alt="Open Bank Project">
  <img src="https://img.shields.io/badge/ACP-merchant__attestation-1e9e5a?labelColor=3a3f4b" alt="ACP merchant_attestation">
</p>

---

**AI agents are starting to shop and pay for us. Every agent-payment protocol checks the buyer's side. Nobody checks the merchant. KYM does.**

Paste a shop's address and KYM runs 15 checks, deterministic and agentic, streams each result as it lands and grades the merchant from 0 to 100: <img src="https://img.shields.io/badge/-trusted-1e9e5a" alt="trusted" valign="middle"> <img src="https://img.shields.io/badge/-caution-e08a1e" alt="caution" valign="middle"> <img src="https://img.shields.io/badge/-risky-d1403a" alt="risky" valign="middle">

Built at **Hack the Transaction** in Milan on 5 December 2026. Sandbox and test data only.

## 🎯 The problem

A person notices when an online shop feels wrong. An agent sees a product, a price and a pay button.

Today's agent-payment protocols each verify something real, but never the merchant:

| Protocol | What it verifies |
|---|---|
| ACP · Agentic Commerce Protocol | The order and the payment credential |
| UCP · Universal Commerce Protocol | What each side is able to do |
| AP2 · Agent Payments Protocol | That the buyer authorised the purchase |
| Visa Intelligent Commerce, Trusted Agent Protocol | The agent, to the merchant |
| Mastercard Agent Pay | The agent and the buyer's consent |
| x402 | That the payment was made |

None of them tells the agent whether the merchant deserves the money.

## 🔐 How KYM works

KYM grades the merchant, with the reasons in plain words, before the agent answers the buyer and again before money moves.

| Grade | Score | The agent |
|---|---|---|
| <img src="https://img.shields.io/badge/-trusted-1e9e5a" alt="trusted"> | 80–100 | proceeds |
| <img src="https://img.shields.io/badge/-caution-e08a1e" alt="caution"> | 50–79 | asks the buyer |
| <img src="https://img.shields.io/badge/-risky-d1403a" alt="risky"> | 0–49 | blocks the payment |

**Critical findings cap the score**, however good the rest looks: blocklisted (max 10), lookalike of a known brand (max 20), IBAN not held by the company (max 25), invalid VAT number (max 30).

**Two tiers of signals**

| | Tier 1 · public signals | Tier 2 · provider signals |
|---|---|---|
| Runs | Anywhere, for any shop | Inside a payment provider such as Stripe |
| Sees | What the merchant shows today | What the merchant does over time |
| Signals | Domain age, lookalike names, VAT number on VIES, Verification of Payee, HTTPS, blocklists, reviews, return policy, payment methods, legal pages | Price history, price against the market for the same product, refunds and disputes, payout account changes, order velocity |
| Status | ✅ Working | 🧪 Designed, shown with simulated data |

Tier 2 catches the hardest case: a shop that looks legitimate for months, then cuts its prices overnight and changes its bank account before disappearing. A website scan has no memory; the provider processing the payments does.

**Three integration points**

1. **Screen.** Before answering the buyer, the agent asks KYM about every merchant it found.
2. **Attest.** The grade travels inside the ACP checkout session as a signed `merchant_attestation`, so no merchant can write its own grade.
3. **Evaluate.** When the agent pays, the provider re-checks the exact basket and allows, escalates or blocks.

KYB verifies who a merchant is on day one. KYM watches what it does afterwards, in a form the buyer's agent can read.

## 💻 The demo

| Page | What it shows |
|---|---|
| **Check a merchant** · `/` | Paste a shop URL and watch 15 live checks build the score |
| **For platforms** · `/#/platforms` | How a payment provider runs KYM: tiers, integration points, contracts |
| **Agent use cases** · `/#/agents` | Five purchases with the agent's answer and every flag explained (fictional) |
| **Live console** · `/#/live` | A provider console evaluating agent payments one by one (simulated) |

Agents get the same verdict over plain HTTP, with no key and nothing to install:

```
GET /agent?url=<merchant>            Markdown report
GET /agent?url=<merchant>&format=json
GET /llms.txt                        instructions for agents
```

## 🚀 Run it

Requires [uv](https://docs.astral.sh/uv/), Node 24 and pnpm.

```bash
cd demo/backend && cp .env.example .env && uv run uvicorn app.main:app --port 8000
```

```bash
cd demo/frontend && pnpm install && pnpm dev
```

Open <http://localhost:5173>, or <http://localhost:5173/?mock=1> to replay scans without the backend. On Windows PowerShell use `python -m uv` and `npx.cmd pnpm`.

Every key in `.env` is optional: a check without its key reports *skipped*. Use **test or sandbox credentials only**, and never commit `.env` (it is gitignored).

| Variable | Enables | Free key |
|---|---|---|
| `OPENROUTER_API_KEY` | The agentic checks (reputation, site audit, return policy, marketplace, prices). Models in `OPENROUTER_MODELS` are tried in order; the default list uses OpenRouter's free models | [openrouter.ai](https://openrouter.ai/keys) |
| `TAVILY_API_KEY` | Web search for the agentic checks | [tavily.com](https://tavily.com) |
| `GOOGLE_SAFE_BROWSING_KEY` | Google Safe Browsing blocklist | Google Cloud console |
| `URLHAUS_AUTH_KEY` | URLhaus malware blocklist | [auth.abuse.ch](https://auth.abuse.ch) |
| `OBP_USERNAME`, `OBP_PASSWORD`, `OBP_CONSUMER_KEY` | Verification of Payee on the Open Bank Project sandbox; without them a local demo bank answers, labelled *simulated* | [Open Bank Project sandbox](https://apisandbox.openbankproject.com) |

Without any key the scan still runs the deterministic checks (domain age, lookalikes, VAT on VIES, HTTPS, hidden instructions for agents and more).

Run the backend tests with `cd demo/backend && uv run pytest`.

## ⚠️ Limits

- A score is a signal, not a verdict or a guarantee.
- Tier 2 covers only the provider's own merchants and runs here on simulated data.
- Merchants, prices and scores on the *Agent use cases* and *Live console* pages are fictional.

---

<sub>© 2026 Jacopo Bellosi and the KYM team. All rights reserved. Public only for review by the Hack the Transaction 2026 jury; not open source. See [LICENSE](LICENSE).</sub>
