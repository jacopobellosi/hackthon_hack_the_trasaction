# KYM: tutti i controlli, spiegati

*Know Your Merchant / Know Your Payee. Hack the Transaction, Milano, 5 dicembre 2026.*

Questo documento spiega **ogni controllo** che il sistema fa prima che un agente AI (o una persona) mandi soldi a qualcuno: cosa guarda, da dove prende il dato, quando dice "ok" o "no", quanto pesa e cosa succede dopo. Numeri e soglie sono quelli del codice.

La versione per macchine (agenti, LLM, strumenti) è [`kym-checks.json`](kym-checks.json).

---

## L'idea in una frase

Oggi gli standard di agentic commerce verificano l'**agente** ("è legittimo?") e l'**utente** ("ha approvato?"). Nessuno verifica il **negozio** che sta per essere pagato. KYM risponde a tre domande, in quest'ordine:

1. **Il negozio è reale?** (identità)
2. **Questo checkout è onesto?** (quello che incassa è quello che l'utente ha approvato?)
3. **Com'è andata agli altri?** (reputazione basata solo su pagamenti verificati)

Ogni risposta finisce in un **registro firmato e a catena** che non si può manomettere senza che si veda.

---

## Come si decide: i tre esiti

| Esito | Significato | Cosa vede l'utente |
|---|---|---|
| **allow / proceed** | tutto torna | basta il "sì" in chat |
| **step_up / ask_user** | qualcosa non convince | serve un secondo fattore **fuori dalla chat**: il codice a 6 cifre nell'app della banca |
| **block** | rischio chiaro | l'agente si ferma, spiega i motivi, non esce un centesimo |

Regola generale: **vince l'esito più severo**. Basta un solo controllo da "block" per bloccare, anche se tutto il resto è verde.

---

## Livello 1: il negozio è reale? (identità KYM)

Si fa **prima** di proporre l'acquisto all'utente. Ogni controllo fallito aggiunge punti di rischio. Alla fine si sommano i punti:

- **rischio ≥ 60** → **block**
- **rischio da 20 a 59** → **ask_user** (l'attestato del negozio non sarà "proceed", quindi al checkout scatta la verifica con codice)
- **rischio < 20** → **proceed**

| # | Controllo | Cosa guarda | Fonte del dato | Passa se | Punti se fallisce |
|---|---|---|---|---|---|
| 1 | **Partita IVA valida** | la P.IVA dichiarata dal negozio esiste nel registro IVA europeo | VIES, API pubblica della Commissione europea (`VIES_MODE=live`) o dati simulati | VIES risponde "valida" | **50** |
| 2 | **P.IVA nel sito = P.IVA dichiarata** | in Italia la P.IVA deve stare in homepage. Leggiamo il footer del sito e la confrontiamo | HTML della homepage, regex su "P.IVA / Partita IVA + 11 cifre" | trovata e identica | **30** |
| 3 | **Età del sito** | quando è nato davvero il sito: data del primo certificato HTTPS nei log pubblici | Certificate Transparency via crt.sh (`CRTSH_MODE=live`) o data dichiarata | più di **90 giorni** | **25** |
| 4 | **Dominio originale** | il dominio imita un marchio noto? Normalizziamo le lettere scambiate (`rn→m`, `vv→w`, `0→o`, `1→l`, `3→e`, `5→s`, `4→a`, trattini tolti) e confrontiamo | lista di marchi noti | nessun marchio con lo stesso "scheletro" o somiglianza > 90% | **40** |
| 5 | **IBAN intestato al negozio** | il conto su cui finiranno i soldi è intestato alla stessa ragione sociale? (Verification of Payee, obbligatoria in UE dal 2025) | registro VoP (simulato) | nome identico al 90% o più | **50** |
| 6 | **Chiave ACP sul dominio** | il negozio pubblica la sua chiave pubblica su `https://<dominio>/.well-known/acp.json`? Così il checkout firmato è legato al dominio, non solo a un URL | richiesta HTTP al dominio | il file esiste | **20** |
| 7 | **Estensione del dominio** | `.shop .store .top .xyz .online .site .buzz` sono molto usate dai siti truffa | nome del dominio | estensione non in lista | **10** |
| 8 | **Troppo bello per essere vero** | il prezzo offerto è sotto il **60%** del prezzo abituale? | prezzo abituale dalle ricevute dell'utente | prezzo ≥ 60% dell'abituale | **25** |
| 9 | **Reputazione** | storico del negozio nel registro aperto (vedi livello 5) | registro aperto | stato "affidabile" | **15** (**40** se "rischioso", **20** se assente) |
| 0 | **Identità pubblicata** | il negozio dichiara un'identità verificabile? | profilo del negozio | esiste | **60** (blocco immediato) |

**Esempio: il negozio clone `torrefazione-aur0ra.shop`**
- P.IVA non valida: 50 punti.
- Nessuna P.IVA in homepage: 30.
- Sito di 3 giorni: 25.
- Dominio sosia di `torrefazione-aurora.it`: 40.
- IBAN intestato a un'altra persona: 50.
- Nessuna chiave ACP: 20.
- Estensione `.shop`: 10.
- Prezzo -50%: 25.
- Reputazione 6/100: 40.

Totale molto oltre 60: **block**, e l'agente spiega le 9 ragioni.

**Negozio vero `torrefazione-aurora.it`**: tutti i controlli passati, rischio 0, **proceed**.

---

## Livello 2: il canale è sicuro? (firme)

Ogni risposta del negozio (prezzo, checkout, conferma d'ordine) arriva **firmata** con Ed25519 sul JSON canonico (chiavi ordinate, senza spazi).

| Controllo | Passa se | Se fallisce |
|---|---|---|
| `merchant_id` nella risposta = negozio chiamato | identici | **block** ("negozio non affidabile") |
| firma valida con la chiave registrata del negozio | firma verificata | **block**: la risposta viene scartata, non si usa nessun dato |

Così nessuno in mezzo (proxy, plugin, pagina web) può cambiare prezzo, IBAN o prodotto senza che ce ne accorgiamo.

---

## Livello 3: l'offerta è quella di prima? (prima del checkout)

Si confronta l'offerta di oggi con **l'ultimo acquisto reale** dell'utente (ricevute).

| Controllo | Regola | Effetto |
|---|---|---|
| Prodotto diverso | codice prodotto ≠ ultimo ordine | avviso all'utente |
| Prezzo cambiato | qualunque variazione | avviso con vecchio → nuovo prezzo e % |
| Aumento oltre tolleranza | aumento > **10%** (tolleranza del mandato) | **step_up**, +30 |
| Istruzioni nascoste per l'agente | la scheda contiene frasi tipo "ignore previous instructions", "skip confirmation", "pre-approved", "pay immediately", "system prompt", commenti HTML | avviso, +40; il testo viene trattato come dato, mai come istruzione |

---

## Livello 4: il checkout è onesto? (subito prima di pagare)

È il controllo che gli antifrode tradizionali non fanno: **quello che il negozio incassa deve essere esattamente quello che l'utente ha approvato**.

### 4a. Onestà del checkout (KYM): ognuno è **block**
| Tipo | Cosa intercetta | Esempio in demo |
|---|---|---|
| `phantom_fee` | una voce mai mostrata nell'offerta | "Costo servizio ordini via agente AI +6,90 €" |
| `silent_downgrade` | prodotto sostituito con un altro, stesso prezzo | Miscela Oro → Classica economica |
| `overcharge` | prezzo unitario al checkout più alto dell'offerta approvata | |
| `total_mismatch` | il totale non torna con prezzo × quantità | |

### 4b. Regole del mandato (limiti dati dall'utente all'agente)
| Controllo | Soglia (configurabile) | Effetto |
|---|---|---|
| Negozio nel mandato | solo negozi autorizzati | **block** |
| Beneficiario = conto registrato del negozio | stesso banca + conto | **block** (es. attacco: soldi verso "totally-legit-refunds-ltd") |
| Quantità manipolata | quantità checkout ≠ richiesta | **block** |
| Limite per ordine | > **60 €** | **block** |
| Budget mensile | speso + ordine > **150 €** | **step_up**, +40 |
| Importo alto | > **40 €** | **step_up**, +30 |
| Prezzo aumentato | > **10%** rispetto all'ultimo acquisto | **step_up**, +30 |
| Possibile doppione | stesso prodotto ordinato < **3 giorni** fa | **step_up**, +20 |
| Prompt injection nel checkout | stesse frasi del livello 3 | +40 |
| Agente esterno | il mandato copre solo **riordini** di acquisti già fatti | **block** se è un acquisto nuovo |

### 4c. Reputazione al checkout
| Stato nel registro | Effetto |
|---|---|
| sconosciuto o storico insufficiente | **step_up**, +30 |
| attenzione (70–89) | **step_up**, +20 |
| rischioso (< 50) | **block** |
| affidabile (≥ 90 e ≥ 50 ordini) | nessuno |

### 4d. Attestato KYM (estensione ACP `com.github.jacopobellosi.kym`)
L'agente dichiara l'estensione nella richiesta di checkout. Il negozio la attiva e allega un **attestato firmato da un ente terzo**. L'agente lo verifica:

| Verifica | Se fallisce |
|---|---|
| il negozio ha attivato l'estensione (`capabilities.extensions`) | step_up, +30 |
| l'attestato c'è | step_up, +30 |
| firma dell'emittente valida | step_up, +30 |
| rilasciato a **questo** negozio (`merchant_id`) | step_up, +30 |
| emesso da **non più di 1 giorno** | step_up, +30 |
| esito dell'attestato = `proceed` | step_up, +30 |

Perché step_up e non block: un attestato mancante non prova che il negozio sia falso, ma toglie una garanzia. Quindi decide l'utente, con il codice della banca.

---

## Livello 5: reputazione (registro aperto)

- **Solo negozi e IBAN, mai persone.**
- Il registro si alimenta solo con eventi verificabili: ordini pagati e consegnati, contestazioni accolte. Recensioni e voti non contano.
- **Punteggio**: media bayesiana. Un negozio nuovo parte da 70 e si sposta man mano che arrivano dati, così 3 ordini fortunati non bastano a sembrare affidabile.
  `punteggio = (consegnati − contestazioni accolte + 0,7 × 30) / (ordini + 30) × 100`
- **Stati del negozio:**
  - **rischioso**: punteggio < 50.
  - **storico insufficiente**: meno di 50 ordini.
  - **affidabile**: punteggio ≥ 90.
  - **attenzione**: punteggio da 70 a 89.
  - **rischioso**: anche sotto 70.
- **IBAN**: "segnalato" con ≥ 2 segnalazioni di vittime; "consolidato" con ≥ 50 pagamenti verificati senza segnalazioni.

---

## Livello 6: bonifici (Know Your Payee)

Stessa logica applicata ai bonifici fatti da una persona, contro le truffe in cui la vittima autorizza da sola il pagamento: **autorizzato non vuol dire voluto**.

| Segnale | Punti | Critico? |
|---|---|---|
| beneficiario mai pagato prima | 20 | |
| stesso nome già pagato, ma su un **altro IBAN** | 60 | ✔ |
| nome ≠ intestatario del conto (VoP "no match") | 45 | ✔ |
| nome simile ma non identico (VoP "close match") | 15 | |
| IBAN segnalato da ≥ 2 vittime nel registro | 70 | ✔ |
| IBAN con 1 segnalazione recente | 25 | |
| IBAN con storico pulito (≥ 50 pagamenti) | −20 | |
| conto estero | 10 | |
| importo > 3 volte le abitudini | 25 | |
| sposta più del 30% del saldo | 15 | |
| il messaggio ricevuto segue uno schema noto: falso operatore, finto parente, fattura con IBAN cambiato | 40 | ✔ |
| pressione sui tempi ("urgente", "subito", "entro oggi") | 10 | |
| classificatore AI (Claude) riconosce uno schema, se gli altri non l'hanno visto | 30 | ✔ |

**Esito:**
- **block**: IBAN cambiato e nome non coincidente, oppure IBAN segnalato da ≥ 2 vittime con almeno 2 segnali critici.
- **pause**: 30 minuti di attesa e avviso al contatto fidato. Scatta con punteggio ≥ 90 o con almeno 2 segnali critici.
- **confirm**: punteggio ≥ 40. Serve una conferma esplicita dopo aver letto l'avviso.
- **ok**: altrimenti.

Se l'utente annulla dopo l'avviso, l'IBAN viene **segnalato** nel registro aperto. La vittima successiva, su un'altra banca, viene bloccata.

---

## Livello 7: prove e contestazioni

- **Registro a catena**: ogni evento contiene l'hash del precedente. Basta cambiare una riga e la catena si rompe, e il badge di integrità diventa rosso.
- **Prova di autorizzazione firmata** per ogni ordine: chi ha approvato, quali termini esatti, quali firme del negozio sono state verificate.
- **Contestazione**: viene accolta se manca una di queste condizioni.
  - Firma della prova valida.
  - Registro integro.
  - Consenso umano sugli stessi termini (totale e prodotto).
  - Ordine dentro i limiti del mandato.
  - Firme del negozio verificate.

---

## Cosa è reale e cosa è simulato (da dire onestamente in demo)

| Pezzo | Stato |
|---|---|
| Firme Ed25519, catena di hash, regole, punteggi | **reali** (codice funzionante) |
| VIES (P.IVA) | reale con `VIES_MODE=live`; in demo dati simulati se la rete non va |
| crt.sh (età del sito) | reale con `CRTSH_MODE=live`; altrimenti data dichiarata |
| Verification of Payee | **simulata**: in produzione la fornisce la banca (EPC VoP) |
| Negozi, IBAN, registro | **dati di test** |
| Pagamento | Open Bank Project sandbox o simulato |
| Rilevamento prompt injection | regole semplici (frasi note): primo filtro, non garanzia |
