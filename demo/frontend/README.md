# KYM frontend

React + Vite + TypeScript + Tailwind + shadcn/ui. Node 24, pnpm.

## Run

```bash
pnpm install
pnpm dev          # http://localhost:5173 — /api is proxied to http://localhost:8000
pnpm build        # type-check + production build (dist/)
pnpm typecheck
```

Start the backend first (see `demo/backend`). To proxy to another port:
`KYM_API_TARGET=http://localhost:8765 pnpm dev`.

## Demo without the backend: `?mock=1`

Open <http://localhost:5173/?mock=1> (or build with `VITE_MOCK=1`). Scans are
replayed from local fixtures (`src/lib/mock/`) with realistic timing; the
"Try" chips under the input run them in one click:

| Input | Result |
|---|---|
| `bottegaverdi.it` (+ test IBAN) | legitimate shop, score ~92, Trusted |
| `amaz0n-offerte.shop` (+ test IBAN) | fake shop: lookalike domain, 5-day-old domain, IBAN holder mismatch, capped at 20 |
| any domain with digits, hyphens or a cheap TLD | fake-shop fixture |
| any other domain | trusted-shop fixture |
| a domain containing `unreachable` | fatal `scan.error` |
| not a URL | inline form error (like the backend's 400) |

Extra query parameters: `&speed=2` replays faster, `&sparse=1` simulates a
scan where most checks could not run (shows the low-coverage rule).

## Code map

- `src/lib/types.ts` – mirror of `demo/backend/app/core/models.py`
- `src/lib/scan.ts` – `POST /api/scans` then `EventSource /api/scans/{id}/events`
- `src/lib/scoring.ts` – live estimate with the same formula as the backend
- `src/hooks/useScan.ts` – events → UI state
- `src/components/` – UI (score gauge, cap banner, check list, ...)
