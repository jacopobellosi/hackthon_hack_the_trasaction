# SEP: Know Your Merchant — signed merchant attestation extension

| Field | Value |
|---|---|
| Title | Know Your Merchant: `merchant_attestation` checkout extension |
| Extension name | `com.github.jacopobellosi.kym` (third-party, reverse-domain as required by `rfc.extensions.md` §3.6) |
| Status | Proposal (not submitted) — built at Hack the Transaction, Milan, 2026-12-05 |
| Type | Major change — new extension, additive, non-breaking |
| Builds on | `rfc.agentic_checkout.md`, `rfc.extensions.md` (Draft 2026-01-27), `rfc.capability_negotiation.md` |
| Schema | [`merchant_attestation.schema.json`](./merchant_attestation.schema.json) |
| Reference implementation | this repository: `merchant/app.py` (merchant side), `backend/app/kym.py` + `backend/app/merchant_client.py` (agent side) |

## Abstract
ACP lets an agent prove who it is to the merchant and lets the payment credential be scoped and delegated. It has no standard way for the **merchant** to prove to the agent that it is a real, registered business and that this checkout comes from it. This SEP adds an optional checkout extension: the merchant presents a short-lived attestation, signed by a third-party attester, inside `CheckoutSession.merchant_attestation`. The agent verifies it before `POST /checkout_sessions/{id}/complete`.

## Motivation
- Agents now buy from merchants they have never seen. A clone shop with a lookalike domain (`torrefazione-aur0ra.shop`), no VAT registration and an IBAN in someone else's name can expose a perfectly valid ACP endpoint. Nothing in the protocol tells the agent "this is not who it claims to be".
- Merchant onboarding today happens once, inside each platform (PSP KYB, agent marketplace approval). The result is not portable and not visible to an agent running elsewhere.
- Industry papers on agentic commerce trust (e.g. Mastercard, Sept 2026) list Know Your Agent, Know Your Customer **and** Know Your Merchant as required pillars. ACP covers the first; this SEP makes the third machine-verifiable.

## Specification

### 1. Negotiation (per `rfc.extensions.md` §3–4)
Agent request:
```json
POST /checkout_sessions
Idempotency-Key: 7c1e...
{ "line_items": [{"id": "AUR-ETIOPIA-1KG", "quantity": 2}],
  "capabilities": { "extensions": ["com.github.jacopobellosi.kym"] } }
```
Merchant response (201), when the extension is active:
```json
{ "id": "cs_...", "status": "ready_for_payment", "currency": "eur",
  "totals": [{"type": "total", "display_text": "Totale", "amount": 3780}],
  "capabilities": { "extensions": [{
      "name": "com.github.jacopobellosi.kym",
      "extends": ["$.CheckoutSession.merchant_attestation"],
      "schema": "https://…/merchant_attestation.schema.json",
      "spec": "https://…/SEP.md" }] },
  "merchant_attestation": {
    "payload": { "type": "kym_attestation/v1", "issued": "2026-12-05", "issuer": "kym.example",
                 "merchant_id": "torrefazione-aurora", "domain": "torrefazione-aurora.it",
                 "legal_name": "Torrefazione Aurora Srl", "decision": "proceed", "risk": 0,
                 "checks": [{"label": "vat_registry", "ok": true}, "..."] },
    "signature": "<base64 Ed25519 over canonical JSON of payload>" } }
```
If the agent did not declare the extension, the merchant MUST omit `merchant_attestation` and agents that do not know the field MUST ignore it (core ACP conformance).

### 2. What an attestation asserts
| Check | Source | Fails on |
|---|---|---|
| `vat_registry` | EU VIES (or national registry) | VAT number missing / invalid / name mismatch |
| `vat_on_site` | merchant homepage | VAT shown on the site differs from declared one |
| `domain_age` | Certificate Transparency (crt.sh) | first certificate < 30 days old |
| `lookalike_domain` | homoglyph skeleton vs known brands | `aur0ra` ≈ `aurora` |
| `payee_name_match` | Verification of Payee | IBAN holder ≠ legal name |
| `acp_key_on_domain` | `https://<domain>/.well-known/acp.json` | key not published on the domain |
| `risky_tld`, `reputation` | registry of verified payments and upheld disputes | — |

### 3. Agent verification (normative)
Before completing the session, an agent that negotiated the extension MUST:
1. verify `signature` with the key of an issuer it trusts (agents keep their own trust list, as with TLS roots);
2. check `payload.merchant_id` and `payload.domain` match the session and the domain serving `/.well-known/acp.json`;
3. reject attestations older than its freshness window (reference: 24 h);
4. treat `decision != "proceed"`, a missing or invalid attestation as **requires_buyer_review**: ask the human, never silently pay.

### 4. Error / message codes
Merchants MAY add to `messages[]`: `{"type": "warning", "code": "kym_attestation_unavailable"}` when the attester cannot be reached.

## Rationale
- **Extension, not core change:** opt-in, zero cost for merchants and agents that ignore it; matches the Extensions Framework design.
- **Third-party attester, not self-signed:** a merchant signing its own credentials proves nothing. Multiple issuers (PSPs, banks, independent registries) can coexist; the agent chooses whom to trust.
- **Short-lived:** a merchant that turns bad (takeover, changed IBAN) loses its attestation within a day without a revocation infrastructure.
- **Complements checkout honesty:** the attestation answers "is this merchant real?". Whether *this* checkout matches the offer the human approved (phantom fees, silent downgrade, overcharge) is checked by the agent against the signed session; the reference implementation does both.

## Backward compatibility
Fully additive. No change to required fields, endpoints or payment flow.

## Security implications
- The extension adds **no** authentication or authorization path; it only adds information the agent uses to decide whether to ask the human (as required by `rfc.extensions.md`).
- Attestations contain business data only (legal name, VAT, domain), never consumer data.
- Replay of an old attestation is bounded by `issued` + freshness window; cross-merchant replay is blocked by the `merchant_id`/`domain` binding.
- Issuer key compromise is the main risk: mitigated by short validity and agent-side trust lists.

## Open questions
- Should the attestation also be fetchable from `/.well-known/acp.json` (discovery before checkout)?
- Standard check vocabulary across countries (VIES is EU-only).
- Registering a neutral namespace instead of `com.github.*` once there is a maintainer.
