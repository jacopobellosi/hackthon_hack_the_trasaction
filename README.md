# 🔎 KYM — Know Your Merchant per agenti AI

> Proposta v3 (12:00): gli standard verificano l'agente e l'utente, nessuno il **negozio**. KYM risponde a: il negozio è reale? (P.IVA VIES, dominio, IBAN intestato, chiave ACP) · il checkout è onesto? (costi fantasma, sovrapprezzo, prodotto sostituito) · com'è andata agli altri? (registro aperto). Codice: `backend/app/kym.py`, API `/api/kym/{merchant}`, tool MCP `verify_merchant`. Copione: [docs/demo-script-kym.md](docs/demo-script-kym.md).

# 🛡️ Autorizzato non vuol dire voluto

> Proposta di posizionamento (11:40): un solo motore per i pagamenti **autorizzati ma manipolati**, fatti da persone (finto operatore della banca, finto parente), da aziende (fattura con IBAN cambiato) o da agenti AI (prompt injection). Attrito proporzionato: ok → conferma informata → pausa 30 min + contatto fidato → blocco. La prova firmata serve a decidere chi rimborsa. Tab **🏦 Bonifico** nella dashboard, codice in `backend/app/guardian.py`.
>
> **🌐 Registro aperto** (`backend/app/registry.py`, API pubblica `/api/registry`, tool MCP `get_merchant_reputation`): reputazione di **negozi e IBAN** (mai di persone) costruita solo da pagamenti con prova firmata e segnalazioni di banche. Ogni truffa fermata segnala l'IBAN; gli agenti lo usano per scegliere dove comprare.

# 🔁 Riordina — lo strato di fiducia per i pagamenti fatti da agenti AI

> Hack the Transaction · Milano · 5 dicembre 2026 · tema *Cyber Risk, Payments & Commerce*

**Il problema aperto.** Gli agenti che comprano esistono già (Grok, ChatGPT, ACP di Stripe, AP2, Visa Intelligent Commerce). Quello che manca è **la prova di chi ha autorizzato cosa**: le reti di pagamento non hanno ancora deciso chi paga quando l'agente sbaglia, i chargeback ricadono sul negozio e "l'ha comprato il mio agente" diventa la scusa perfetta per il friendly fraud. Riordina è lo strato che **qualunque agente** attraversa prima di pagare: mandato firmato, controllo proporzionato al rischio, **prova di autorizzazione firmata** utilizzabile nelle contestazioni. Il bot del riordino è il caso d'uso della demo.

**Il caso d'uso.** Ogni mese ricompriamo online le stesse cose (caffè, crocchette, lenti a contatto...). Farlo fare a un agente AI è comodo, ma oggi vuol dire dargli la carta e sperare che non sbagli, che non venga ingannato da una pagina web o che non paghi il conto sbagliato.

**Soluzione.** Scrivi su Telegram *"comprami il caffè come l'ultima volta"*. Riordina:
1. trova l'ultimo acquisto nelle **ricevute email** e nei **movimenti bancari** (Open Bank Project);
2. chiede il prezzo di oggi al negozio su un **canale firmato** (Ed25519, solo negozi nel registro verificato);
3. ti mostra **cosa è cambiato** (prezzo, disponibilità, alternativa) e chiede conferma;
4. passa il checkout a un **motore di rischio** che applica il tuo **mandato** (limiti per ordine/mese, negozi ammessi, tolleranza prezzo);
5. **verifica proporzionata al rischio**: riordino identico → basta la conferma in chat; prezzo +30% o importo alto → **codice dall'app della banca** (fuori dalla chat); conto beneficiario diverso o prompt injection → **blocco**;
6. paga via **OBP** (transaction request) e conferma l'ordine al negozio;
7. tutto finisce in un **registro delle autorizzazioni a catena di hash**: chi ha autorizzato cosa, su quali termini esatti.

8. ogni ordine ha una **prova di autorizzazione firmata** (Ed25519) che banca o negozio verificano in caso di contestazione: chargeback respinto se l'utente ha davvero autorizzato, rimborso se no;
9. qualunque agente esterno (Grok, ChatGPT, Claude...) si collega via **server MCP** o `POST /api/v1/authorize` e passa dagli stessi controlli.

Le domande del brief a cui risponde: agente che paga restando sotto il controllo dell'utente · la transazione riflette ciò che l'utente vuole · frode con verifica proporzionata · registro chiaro di chi ha autorizzato.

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
