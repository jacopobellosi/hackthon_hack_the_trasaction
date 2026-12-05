# Estensione ACP Know Your Merchant — sintesi

Il testo completo, in inglese e nel formato SEP richiesto dal repo ufficiale ACP, è in [`spec/kym-extension/SEP.md`](../spec/kym-extension/SEP.md). Lo schema JSON è in [`spec/kym-extension/merchant_attestation.schema.json`](../spec/kym-extension/merchant_attestation.schema.json).

## Come si inserisce in ACP
ACP (OpenAI + Stripe, github.com/agentic-commerce-protocol) definisce le sessioni di checkout (`POST /checkout_sessions`, `/complete`, ...) e un **Extensions Framework** (`rfcs/rfc.extensions.md`): l'agente dichiara nella richiesta le estensioni che capisce (`capabilities.extensions`), il negozio risponde con quelle attive e i campi che aggiunge (`extends`, JSONPath). Le estensioni di terzi usano un nome reverse-domain.

La nostra estensione è `com.github.jacopobellosi.kym` e aggiunge un solo campo: `$.CheckoutSession.merchant_attestation`.

## Flusso
1. L'agente chiede il checkout con `capabilities.extensions: ["com.github.jacopobellosi.kym"]` e `Idempotency-Key`.
2. Il negozio risponde (201) dichiarando l'estensione attiva e allegando l'attestazione KYM firmata da un emittente terzo.
3. L'agente verifica: firma dell'emittente, `merchant_id`/dominio coerenti, emessa da meno di 24 ore, esito `proceed`. Se qualcosa non torna, chiede all'utente (step-up), non paga da solo.
4. In più l'agente controlla che il checkout firmato corrisponda all'offerta approvata (costi fantasma, prodotto sostituito, sovrapprezzo): blocco.

## Perché è credibile come proposta
- Additiva, opzionale, non tocca i campi obbligatori: rispetta le regole del framework.
- Non introduce nuove vie di autenticazione/autorizzazione (vietate dal framework): aggiunge solo informazioni per decidere.
- Reciprocità: ACP oggi fa conoscere l'agente al negozio; con KYM anche il negozio si fa conoscere all'agente.

## Come si propone davvero
Nel repo ACP le modifiche passano come **SEP**: una GitHub Issue con etichette `SEP` e `proposal`, poi serve un maintainer che la sponsorizzi. Per una PR serve firmare il CLA. Non l'abbiamo inviata: è pronta in `spec/kym-extension/SEP.md`.
