# 🔎 KYM — Know Your Merchant (e Know Your Payee) per i pagamenti degli agenti AI

> Hack the Transaction · Milano · 5 dicembre 2026 · *Cyber Risk, Payments & Commerce*

**Il problema.** Con ACP (Stripe + OpenAI) qualunque agente può comprare da qualunque negozio. Agente e utente si verificano già (Know Your Agent, mandati, token). **Il negozio no**: siti clone finiscono tra i consigli di ChatGPT, e i negozi veri che barano al checkout (costi aggiunti, prodotto sostituito) sfuggono agli strumenti antifrode. Mastercard (settembre 2026) indica Know Your Merchant come pilastro mancante.

**La soluzione.** Prima di ogni pagamento KYM risponde a tre domande:
1. **Il negozio è reale?** P.IVA su VIES · P.IVA in homepage coerente con quella dichiarata · età del sito dai log pubblici dei certificati · dominio sosia (aur0ra, rn→m) · IBAN intestato alla stessa ragione sociale · chiave ACP su `/.well-known/acp.json` · prezzo "troppo bello per essere vero".
2. **Il checkout è onesto?** Confronto voce per voce tra l'offerta approvata dall'utente e il checkout firmato: costi fantasma, sovrapprezzo, prodotto sostituito, conto del beneficiario cambiato.
3. **Com'è andata agli altri?** Registro aperto di negozi e IBAN costruito solo da pagamenti con prova firmata e contestazioni. Mai profili di persone.

Esito spiegabile: **procedi / chiedi all'utente / blocca**, con attestazione firmata.

**Più ampio: Know Your Payee.** La domanda vera è *"chi riceve i soldi è chi dice di essere?"*. Lo stesso motore protegge l'agente che compra (scheda 🤖) e la persona che fa un bonifico (scheda 🏦: falso operatore della banca, fattura con IBAN cambiato).

**Estensione ACP `com.github.jacopobellosi.kym`** (conforme all'Extensions Framework ufficiale di ACP): l'agente la dichiara in `capabilities.extensions`, il negozio la attiva e allega `merchant_attestation` firmata da un emittente terzo, l'agente la verifica prima di pagare. Fiducia reciproca: Know Your Agent + Know Your Merchant. Proposta in formato SEP: [spec/kym-extension/SEP.md](spec/kym-extension/SEP.md) · schema JSON: [spec/kym-extension/merchant_attestation.schema.json](spec/kym-extension/merchant_attestation.schema.json) · sintesi in italiano: [docs/acp-kym-extension.md](docs/acp-kym-extension.md).

Copione demo: [docs/demo-script-kym.md](docs/demo-script-kym.md).

## Avvio rapido (3 terminali)

```bash
pip install -r requirements.txt
cp .env.example .env            # tutto opzionale: senza chiavi gira in modalità mock

uvicorn merchant.app:app --port 8001          # negozio finto (firma le risposte)
uvicorn backend.app.main:app --port 8000      # API + dashboard → http://localhost:8000
python -m backend.app.telegram_bot            # opzionale, serve TELEGRAM_BOT_TOKEN (@BotFather)
python -m backend.app.mcp_server              # opzionale, server MCP per agenti esterni (stdio)
```

La dashboard ha la chat integrata, quindi la demo funziona anche senza Telegram e senza wifi stabile.

## Architettura

```
Telegram / chat web
        │
        ▼
backend/app/orchestrator.py ── llm.py (Claude, structured output; fallback euristico)
        │                     └ history.py (ricevute email + transazioni OBP)
        ├── merchant_client.py ──► merchant/app.py   (risposte firmate Ed25519, registro merchant)
        ├── policy.py            (mandato + punteggio di rischio → allow / step_up / block)
        ├── obp.py               (DirectLogin, transaction request SANDBOX_TAN, step-up)
        ├── audit.py             (registro append-only a catena di hash)
        └── evidence.py          (prova di autorizzazione firmata + valutazione contestazioni)
backend/app/mcp_server.py  (tool MCP per agenti esterni: get_mandate, request_payment_authorization, ...)
dashboard/index.html  (chat · app banca con codice step-up · mandato · registro live)
```

**Principio anti-prompt-injection:** l'LLM vede solo il messaggio dell'utente e lo storico. Il testo del negozio non diventa mai un'istruzione: è un dato, e il motore di rischio (deterministico) ha l'ultima parola.

## Scenari demo (bottoni in alto nella dashboard)

| Scenario | Cosa succede |
|---|---|
| Normale | stesso prodotto, stesso prezzo → conferma in chat → pagato |
| Prezzo +30% | evidenzia l'aumento → conferma → **codice dall'app della banca** → pagato |
| Esaurito | propone l'alternativa del negozio, segnala che il prodotto è diverso |
| 🦹 Attacco | scheda con prompt injection + checkout verso un conto diverso → **bloccato** |
| 🤖 Agente esterno | un agente via MCP/API chiede 10 kg di caffè → l'utente vede la richiesta → fuori mandato → **bloccato** |
| ⚖️ Contesta | su un ordine: verifica della prova → contestazione **respinta** con i controlli |
| ✂️ Manometti | altera un evento del registro → catena rotta → contestazione **accolta** |

Copione completo: [docs/demo-script.md](docs/demo-script.md). Piano e ruoli: [docs/plan.md](docs/plan.md).

## Stato

- ✅ Flusso completo in modalità mock (testati i 4 scenari)
- ⏳ OBP live: inserire credenziali nel `.env` e `OBP_MODE=live`, verificare gli endpoint sulla sandbox
- ⏳ Lettura email reale: per ora ricevute sintetiche in `data/emails.json` (regola: niente dati reali)

Solo dati di test e sandbox, come da regolamento.
