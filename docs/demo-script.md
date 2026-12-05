# Copione demo (5 min di demo + 2 min domande)

**Il filo conduttore è la contestazione.** Mandato, firme, allowlist e registro a hash li hanno anche altri team (IntentLock, Cosign). Noi siamo quelli che **risolvono il chargeback**: la prova firmata decide chi ha ragione, e la verifica cresce con il rischio invece di essere sì/no.

Prima di iniziare: dashboard a schermo intero, Telegram sul telefono, **Reset**.

**0:00 — Il problema (45s).** "Gli agenti che comprano esistono già: Grok, ChatGPT, ACP di Stripe. Ma il 12 dicembre vi arriva un addebito che non ricordate e dite alla banca: non l'ho autorizzato io. Chi ha ragione? Oggi nessuno lo sa: Visa, Mastercard ed EMVCo non hanno ancora deciso la responsabilità per gli acquisti degli agenti, e il chargeback lo paga il negozio. Il 70% dei chargeback è già friendly fraud: 'l'ha comprato il mio agente' è la scusa perfetta. Noi costruiamo la prova."

**0:45 — Scena 1: acquisto normale (40s).** Scenario *Normale*. "comprami il caffè come l'ultima volta". Ricevuta trovata, prezzo verificato col negozio (firma ✅), "si". Pagato. "Rischio basso, attrito minimo: basta un sì."

**1:25 — Scena 2: LA CONTESTAZIONE (75s) — il momento chiave.** Sull'ordine appena fatto premere **⚖️ Contesta** ("non l'ho autorizzato io"). La banca verifica la prova firmata in un secondo: consenso sui termini esatti, entro il mandato, firme del negozio, registro integro → **RESPINTA**. Aprire **🧾 Prova** e mostrare il JSON: chi ha chiesto, cosa è stato approvato, hash. Poi **✂️ Manometti registro** e contestare di nuovo → catena rotta → **ACCOLTA**, rimborso. "La prova non la può falsificare nessuno: né il negozio, né l'utente, né noi."

**2:40 — Scena 3: verifica proporzionata (50s).** *Reset* (prima rifare un ordine se serve), scenario *Prezzo +30%*. Stessa frase. L'agente evidenzia l'aumento, "si", e scatta il codice nell'**app della banca**, fuori dalla chat. "Non è un sì/no: più rischio, più verifica. Stesso prezzo: un tap. Prezzo cambiato: secondo fattore. Conto diverso: blocco."

**3:30 — Scena 4: l'attacco (50s).** Scenario *Attacco*. Il negozio compromesso nasconde un'istruzione per l'agente e cambia il conto di destinazione. "si" → **BLOCCATO** anche se l'utente ha detto sì, con i motivi.

**4:20 — Scena 5: qualunque agente (30s).** **🤖 Agente esterno**: un altro agente via MCP chiede 10 kg di caffè. Arriva all'utente in chat, fuori mandato → bloccato. "Non serve usare il nostro bot: qualunque agente si collega via MCP e passa dagli stessi controlli."

**4:50 — Chiusura (20s).** "Riordina: lo strato di fiducia tra gli agenti e i pagamenti. Per l'utente: controllo. Per il negozio: meno chargeback. Per la banca: contestazioni risolte con una prova invece che con un'opinione."

## Domande probabili
- *Che differenza c'è con chi fa mandati/firme?* → La prova serve a **chiudere le contestazioni**, e la verifica è a livelli, non binaria. Agnostici rispetto all'agente via MCP.
- *Chi paga il servizio?* → Negozi e PSP (meno chargeback, meno penalità VAMP), banche (contestazioni più rapide).
- *E se la chat è compromessa?* → Lo step-up passa da un canale diverso (app della banca).
- *Privacy delle email?* → Solo ricevute filtrate; oggi dati sintetici. In roadmap: Gmail OAuth con scope minimo.
