# KYM · Know Your Merchant

**AI agents are starting to shop and pay for us. Every agent-payment protocol checks the buyer's side. Nobody checks the merchant. KYM does.**

Built at Hack the Transaction 2026 (Milan, 5 December 2026). Sandbox and test data only.

## The problem

A person notices when an online shop feels wrong. An agent sees a product, a price and a pay button.

The protocols agents use today each solve a real problem, but all of them verify the agent, the buyer's consent or the payment credential:

| Protocol | What it verifies |
|---|---|
| ACP (Agentic Commerce Protocol) | The order and the payment credential |
| UCP (Universal Commerce Protocol) | What each side is able to do |
| AP2 (Agent Payments Protocol) | That the buyer authorised the purchase |
| Visa Intelligent Commerce, Trusted Agent Protocol | The agent, to the merchant |
| Mastercard Agent Pay | The agent and the buyer's consent |
| x402 | That the payment was made |

None of them tells the agent whether the merchant deserves the money.

## The solution

KYM gives the agent a grade for the merchant, with the reasons in plain words, before it answers the buyer and again before money moves.

- **Score 0 to 100.** 80 and above is *Trusted*, 50 to 79 is *Caution*, below 50 is *Risky*.
- **Decision.** Trusted: proceed. Caution: the agent must ask the buyer. Risky: block.
- **Critical findings cap the score**, whatever else looks good: on a blocklist (max 10), lookalike of a known brand (max 20), IBAN holder is not the company (max 25), VAT number invalid (max 30).

### Two tiers

| | Tier 1: public signals | Tier 2: provider signals |
|---|---|---|
| Runs | Anywhere, for any shop | Inside a payment provider such as Stripe |
| Sees | What the merchant shows the world today | What the merchant does over time, next to its competitors |
| Signals | Domain age, lookalike names, VAT number and VIES, Verification of Payee, HTTPS, blocklists, reviews, return policy, payment methods, legal pages | Price history per product, landed price against the market for the same GTIN, refunds and disputes, payout account changes, order velocity |
| Status | **Working in this repository** | Designed and shown with simulated data |

Tier 2 is what catches the hardest case: a shop that looks legitimate for months, then cuts its prices overnight and changes its bank account before disappearing. A website scan has no memory. The provider that processes the payments does.

### Three integration points

1. **Screen**: before the agent answers the buyer, it asks KYM about every merchant it found.
2. **Attest**: the grade travels inside the ACP checkout session as a signed `merchant_attestation`, so a merchant cannot write its own grade.
3. **Evaluate**: when the agent pays, the provider re-checks the exact basket and allows the payment, asks the buyer or blocks it.

KYM does not replace onboarding checks (KYB). KYB verifies who a merchant is on day one. KYM watches what it does afterwards, and makes the answer readable by the buyer's agent.

## What is in the demo

| Page | Address | What it shows | Data |
|---|---|---|---|
| Check a merchant | `/` | Paste a shop URL and get the score, with 14 checks streaming in | Real checks, live |
| For platforms | `/#/platforms` | How a payment provider runs KYM: tiers, integration points, contracts | Explanation |
| Agent use cases | `/#/agents` | Five purchases with the agent's answer, and every flag with examples | Fictional |
| Live console | `/#/live` | A provider console with agent payments evaluated one by one | Simulated |

There is also an API for agents, with no key and nothing to install:

```
GET /agent?url=<merchant>          Markdown report
GET /agent?url=<merchant>&format=json
GET /llms.txt                      instructions for agents
```

Everything labelled "proposed" on the pages is the contract we are putting forward, not an existing provider API.

## Run it on Windows

You need Python 3.12 or newer and Node 24. Open two PowerShell windows.

**Terminal 1, backend (port 8000)**

```powershell
cd demo\backend
python -m pip install uv
python -m uv run uvicorn app.main:app --port 8000
```

`uv` downloads the right Python version and the dependencies on first run. The backend is ready when it prints `Uvicorn running on http://127.0.0.1:8000`.

**Terminal 2, site (port 5173)**

```powershell
cd demo\frontend
npx.cmd --yes pnpm install
npx.cmd --yes pnpm dev
```

Use `npx.cmd`, because PowerShell blocks `npx` by default. Then open <http://localhost:5173>.

On macOS and Linux the commands are the same with `uv` and `pnpm` called directly.

### Keys

Every key is optional. A check without its key reports "skipped".

```powershell
cd demo\backend
copy .env.example .env
```

Fill in `.env` with **test or sandbox credentials only**. The file is ignored by Git and must never be committed.

### Without the backend

Open <http://localhost:5173/?mock=1>. Scans are replayed from local fixtures. The three explanatory pages never need the backend.

## Repository layout

```
demo/
  backend/     FastAPI. One file per check in app/checks, scoring in app/core, agent API in app/agent.py
  frontend/    React, Vite, TypeScript, Tailwind. Pages in src/pages
backend/ merchant/ dashboard/ spec/ docs/     the earlier prototype (see below)
```

Tests: `python -m uv run pytest` in `demo/backend`, `npx.cmd pnpm typecheck` in `demo/frontend`.

## Earlier prototype (same repository)

Before the site, we built an end-to-end prototype of the agent side: an agent that buys over ACP from a mock merchant, verifies a signed `merchant_attestation`, and keeps a tamper-evident audit log. It lives in `backend/`, `merchant/` and `dashboard/`, with the ACP extension proposal in `spec/kym-extension/`. See [docs/README-prototype.md](docs/README-prototype.md) and [docs/guida-test.md](docs/guida-test.md).

## Limits

- A score is a signal, not a verdict or a guarantee.
- Tier 2 covers only the provider's own merchants. Any other shop gets tier 1.
- Tier 2 in this repository is a design with simulated data. It needs a provider's real records to run.
- All merchants, prices and scores on the "Agent use cases" and "Live console" pages are fictional.

## Licence

Copyright (c) 2026 Jacopo Bellosi and the KYM team. **All rights reserved.**

This repository is public so that the Hack the Transaction 2026 jury can review it. It is not open source. No permission is granted to use, copy, modify or distribute any part of it without prior written consent. See [LICENSE](LICENSE).
