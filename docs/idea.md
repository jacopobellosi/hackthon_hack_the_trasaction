# Idea e specifica — Riordina

## Posizionamento (deciso alle 10:45)
L'acquisto fatto da agenti è già coperto (ACP, AP2, Visa/Mastercard, Grok/ChatGPT). Il problema aperto è **la responsabilità**: chi paga quando l'agente sbaglia, come si dimostra l'autorizzazione in un chargeback. Fonti: Finextra 22/11/2026 ("the forgotten mandate"), Yahoo Finance (EMVCo non risolve la liability), Sardine (70% dei chargeback = friendly fraud), NY DFS 3/12/2026 (consultazione sugli agenti AI per i consumatori).
Riordina = **strato di fiducia agent-agnostico**: mandato + controllo proporzionato + **prova di autorizzazione firmata**. Il riordino ricorrente è il caso d'uso dimostrativo.

## Concorrenza all'hackathon e differenziazione
- **IntentLock**: mandato Ed25519, agent passport, anti-replay, allowlist esercenti/IBAN, registro SHA-256, demo "65€ passa / 89€ bloccato per injection".
- **Cosign**: molto rifinito, Human Pass via OBP, passkey, Stripe test, anti-bagarini.
- **Noi ci distinguiamo su tre cose**: (1) la **contestazione/chargeback risolta dalla prova firmata** è il cuore della demo; (2) **verifica proporzionata a livelli** (tap / secondo fattore / blocco), non sì-no; (3) **agnostici rispetto all'agente** via MCP.
- Non competere su "abbiamo anche noi firme e allowlist": quelle sono il minimo, non il messaggio.

## Utente e caso d'uso
Persona che ricompra ogni mese gli stessi prodotti online (es. caffè in grani da una torrefazione che non si trova al supermercato). Vuole dire al bot "comprami il caffè come l'ultima volta" e non pensarci più, ma senza dare carta bianca a un agente.

## Flusso
1. **Richiesta** (Telegram o chat web) → Claude estrae intento, prodotto e quantità (structured output). Fallback euristico se l'LLM non risponde.
2. **Storico**: ricevuta email più recente che corrisponde (sintetica) + movimenti OBP.
3. **Preventivo firmato** dal negozio: prezzo attuale, disponibilità, eventuale alternativa. Firma Ed25519 verificata con la chiave del registro dei merchant.
4. **Conferma 1 (umano)**: proposta con le differenze rispetto all'ultima volta. Viene registrato l'hash dei termini esatti approvati (ricevuta di consenso).
5. **Checkout firmato** → **motore di rischio**:
   - beneficiario = conto registrato del merchant? altrimenti BLOCCO
   - quantità/prezzo/totale = quelli approvati? altrimenti BLOCCO
   - importo oltre il limite per ordine del mandato → BLOCCO
   - prompt injection nel testo del negozio → segnalazione e rischio aumentato
   - prezzo oltre tolleranza, importo sopra soglia, budget mensile, possibile doppione → STEP-UP
6. **Step-up**: codice a 6 cifre nell'"app della banca" (canale diverso dalla chat). Chi controlla solo la chat o un agente compromesso non può approvare da solo.
7. **Pagamento** OBP (transaction request) → conferma ordine al negozio → messaggio finale.
8. **Registro** append-only a catena di hash, verificabile (`/api/audit` → integrity).

## Perché vince sui criteri
- **Esecuzione tecnica**: flusso end-to-end funzionante, 4 scenari live.
- **Rilevanza**: unisce commerce (riordino), payments (OBP) e cyber risk (firma, injection, IBAN swap).
- **Sicurezza e fiducia**: mandato, consenso legato ai termini esatti, step-up fuori banda, audit a catena di hash.
- **Impatto/originalità**: caso d'uso quotidiano e concreto; il protocollo merchant firmato è lo stesso schema dell'agentic commerce (ACP di Stripe/OpenAI, AP2 di Google).
- **Chiarezza demo**: una schermata con chat, app banca e registro live.

## Fuori scope oggi (da dire alla giuria come roadmap)
Lettura reale della Gmail via OAuth, PayPal/Stripe lato acquirente, WhatsApp Business, passkey/WebAuthn al posto dell'OTP, Stripe Shared Payment Token per non esporre mai la carta all'agente.
