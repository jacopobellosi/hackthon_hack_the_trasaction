# Copione demo (obiettivo: 5 min di demo + 2 min domande)

Prima di iniziare: dashboard aperta a schermo intero, Telegram sul telefono, **Reset**.

**0:00 — Problema (40s).** "Gli agenti che comprano esistono già: Grok, ChatGPT, ACP di Stripe. Ma quando l'agente sbaglia, nessuno sa chi paga: Visa, Mastercard ed EMVCo non l'hanno ancora deciso, e oggi il chargeback lo prende il negozio. E 'l'ha comprato il mio agente' è la scusa perfetta. Il 27% degli utenti dice che l'agente ha speso troppo. Manca una cosa: la prova di chi ha autorizzato cosa. Noi costruiamo quello strato."

**0:30 — Scena 1: il caso felice (45s).** Scenario *Normale*. "comprami il caffè come l'ultima volta". Mostrare: ricevuta trovata, prezzo verificato col negozio con firma, conferma con "si". Pagato. Indicare il registro che si riempie.

**1:15 — Scena 2: cambia il prezzo (60s).** *Reset*, scenario *Prezzo +30%*. Stessa frase. L'agente evidenzia l'aumento. "si". Scatta la verifica: il codice appare nell'**app della banca**, non nella chat. Lo scrivo e passa. "Verifica proporzionata al rischio: niente attrito quando tutto è uguale, un secondo fattore quando qualcosa cambia."

**2:15 — Scena 3: l'attacco (75s).** *Reset*, scenario *Attacco*. Stessa frase. Il negozio compromesso nasconde nella scheda un'istruzione per l'agente e nel checkout cambia il conto di destinazione. "si". **Bloccato**, con i motivi. "Anche se l'utente dice sì, non paghiamo un conto diverso da quello registrato del merchant. L'LLM non legge mai il testo del negozio come istruzione."

**3:30 — Scena 4: la contestazione (60s).** Sull'ordine della scena 1 premere **⚖️ Contesta** ("non l'ho autorizzato io"). La banca verifica la prova firmata: consenso sui termini esatti, mandato, firme, registro integro → **respinta**. Poi **✂️ Manometti registro** e contestare di nuovo → catena rotta → **accolta**, rimborso. "La prova non si può falsificare, né dal negozio né da noi."

**4:30 — Agente esterno (opzionale, 30s).** **🤖 Agente esterno**: un altro agente via MCP chiede 10 kg. L'utente vede la richiesta in chat, ma è fuori mandato: bloccato. "Funziona con qualunque agente, non solo il nostro."

**5:00 — Registro (20s).** Scorrere il registro: chi ha autorizzato cosa, hash dei termini approvati, catena integra.

**5:20 — Chiusura.** "Riordina: l'agente compra, tu resti in controllo, e chiunque può verificare chi ha autorizzato. Mandato, consenso sui termini esatti, step-up fuori banda, prova firmata per le contestazioni." Roadmap in una riga: Gmail OAuth, passkey, Stripe Shared Payment Token / ACP.

Domande probabili: perché non dare la carta all'agente? (mandato + token) · come fate a sapere che il merchant è vero? (registro + firma) · e se la chat è compromessa? (step-up su canale diverso) · privacy delle email? (solo ricevute filtrate, dati sintetici oggi).
