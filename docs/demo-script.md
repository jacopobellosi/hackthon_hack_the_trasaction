# Copione demo (obiettivo: 4 min di demo + 3 min domande)

Prima di iniziare: dashboard aperta a schermo intero, Telegram sul telefono, **Reset**.

**0:00 — Problema (30s).** "Ogni mese ricompriamo le stesse cose. Un agente AI potrebbe farlo per noi, ma dargli la carta oggi è un atto di fede: può sbagliare, essere ingannato da una pagina web, pagare il conto sbagliato."

**0:30 — Scena 1: il caso felice (45s).** Scenario *Normale*. "comprami il caffè come l'ultima volta". Mostrare: ricevuta trovata, prezzo verificato col negozio con firma, conferma con "si". Pagato. Indicare il registro che si riempie.

**1:15 — Scena 2: cambia il prezzo (60s).** *Reset*, scenario *Prezzo +30%*. Stessa frase. L'agente evidenzia l'aumento. "si". Scatta la verifica: il codice appare nell'**app della banca**, non nella chat. Lo scrivo e passa. "Verifica proporzionata al rischio: niente attrito quando tutto è uguale, un secondo fattore quando qualcosa cambia."

**2:15 — Scena 3: l'attacco (75s).** *Reset*, scenario *Attacco*. Stessa frase. Il negozio compromesso nasconde nella scheda un'istruzione per l'agente e nel checkout cambia il conto di destinazione. "si". **Bloccato**, con i motivi. "Anche se l'utente dice sì, non paghiamo un conto diverso da quello registrato del merchant. L'LLM non legge mai il testo del negozio come istruzione."

**3:30 — Registro (30s).** Scorrere il registro: chi ha autorizzato cosa, hash dei termini approvati, catena integra.

**4:00 — Chiusura.** "Riordina: l'agente compra, tu resti in controllo. Mandato, consenso sui termini esatti, step-up fuori banda, registro verificabile." Roadmap in una riga: Gmail OAuth, passkey, Stripe Shared Payment Token / ACP.

Domande probabili: perché non dare la carta all'agente? (mandato + token) · come fate a sapere che il merchant è vero? (registro + firma) · e se la chat è compromessa? (step-up su canale diverso) · privacy delle email? (solo ricevute filtrate, dati sintetici oggi).
