# Guida: come testare KYM in locale (Windows)

Tempo: circa 15 minuti per tutto il giro. Ogni test dice **cosa fare** e **cosa devi vedere**. Se vedi altro, è un bug: fai uno screenshot e mandalo.

---

## 0. Avvio

Apri PowerShell nella cartella del progetto:

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
python -m uvicorn merchant.app:app --port 8001
```

Apri un **secondo** PowerShell nella stessa cartella:

```powershell
python -m uvicorn backend.app.main:app --port 8000
```

Lascia aperte tutte e due le finestre.

### I due indirizzi
| Indirizzo | Cos'è | Cosa vedi |
|---|---|---|
| **http://localhost:8000** | la **dashboard**, cioè la demo | la pagina con chat, pannelli e registro |
| http://localhost:8001 | il **negozio finto** (solo API) | `{"detail":"Not Found"}` ed è **normale**: il negozio non ha una home |

Pagine del negozio utili da aprire:
- http://localhost:8001/site/torrefazione-aurora : homepage del negozio vero, con la P.IVA nel footer
- http://localhost:8001/site/torrefazione-aur0ra : homepage del clone, senza P.IVA
- http://localhost:8001/site/torrefazione-aurora/.well-known/acp.json : chiave pubblica del negozio vero
- http://localhost:8001/site/torrefazione-aur0ra/.well-known/acp.json : risponde 404, perché il clone non ha la chiave

**Regola d'oro:** premi **Reset** (in alto a destra) prima di ogni test.

---

## Come leggere la dashboard
Al centro c'è il pannello **"Possiamo pagare questo negozio?"**, con le tre domande che l'agente si fa prima di pagare:
1. **Il negozio è reale?** Ci sono 7-9 controlli e la barra del rischio: sotto 20 punti procede, da 20 a 59 chiede all'utente, da 60 in su blocca. Ogni controllo mostra **cosa guardiamo** (la fonte del dato) e **perché** conta. Se fallisce, mostra quanti punti di rischio aggiunge.
2. **Il checkout è onesto?** A sinistra c'è quello che l'utente ha approvato, a destra quello che il negozio chiede nel checkout firmato. Sotto ci sono i 7 controlli: firma, prodotto, prezzo, costi nascosti, totale, conto di destinazione, attestato ACP.
3. **Com'è andata agli altri?** La reputazione nel registro aperto.

## 1. Acquisto normale (deve passare)
1. Scenario **Normale**.
2. In chat scrivi `riordina il caffè come la settimana scorsa`.
3. **Devi vedere:** in chat l'ultimo acquisto (18,90 €) e la proposta. Al centro, il passo 1 è verde con **7/7 controlli** e rischio 0.
4. Scrivi `si`.
5. **Devi vedere:** `✅ Fatto! Ordine ORD-... confermato`. Al centro compare il passo 2 con le due colonne uguali, tutto verde, ed `Estensione ACP attiva`. A destra l'ordine compare negli Ordini e il registro ha la catena integra.

## 2. Negozio clone (deve bloccare)
1. Premi **🎭 Agente trova un negozio clone**.
2. **Devi vedere:** il messaggio `🛑 Ho fermato l'agente...` con **9 motivi**: P.IVA non valida, niente P.IVA nel sito, sito di 3 giorni, dominio sosia, IBAN di un altro, nessuna chiave ACP, `.shop`, prezzo troppo basso, reputazione 6/100.
3. Al centro la barra del rischio è in fondo a destra (270 punti) e ogni controllo rosso spiega cosa abbiamo guardato e perché. Il passo 2 dice "Non raggiunto".

## 3. Costo fantasma (deve bloccare)
1. Scenario **💸 Costo fantasma**, poi chiedi il caffè in chat e rispondi `si`.
2. **Devi vedere:** in chat `⛔ Ho BLOCCATO il pagamento`. Al centro, nel passo 2, la colonna del negozio ha una riga rossa `➕ Costo servizio ordini via agente AI 6,90 €` e il totale 25,80 invece di 18,90. ❌ su "nessun costo nascosto" e su "totale".

## 4. Prodotto sostituito (deve bloccare)
1. Scenario **🔄 Prodotto sostituito**, poi caffè e `si`.
2. **Devi vedere:** il blocco. Al centro, nel passo 2, la colonna del negozio mostra la miscela Classica economica e c'è ❌ su "stesso prodotto".

## 5. IBAN dirottato (deve bloccare)
1. Scenario **🦹 IBAN dirottato**, poi caffè e `si`.
2. **Devi vedere:** il blocco con due motivi: conto diverso da quello registrato (`totally-legit-refunds-ltd`) e prompt injection. Al centro c'è ❌ su "soldi al conto del negozio".

## 6. Prezzo aumentato (verifica con il codice della banca)
1. Scenario **Prezzo +30%**, poi caffè.
2. **Devi vedere:** l'avviso `prezzo cambiato: 18.90 -> 24.57 EUR (+30%)`.
3. Rispondi `si`. **Devi vedere:** `🔐 Serve una verifica in più` e un codice a 6 cifre nel pannello **app della banca**.
4. Scrivi in chat quel codice. **Devi vedere:** ordine confermato a 24,57 €.
5. Prova anche a scrivere un codice sbagliato: deve rispondere `Codice errato, riprova`.

## 7. Prodotto esaurito
1. Scenario **Esaurito**, poi caffè.
2. **Devi vedere:** `😕 ... esaurito. Il negozio propone: Aurora 100% Arabica a 21,50 €`.
3. Rispondi `si`. Deve chiedere il codice della banca (prezzo +14%). Inseriscilo: ordine confermato.

## 8. Agente esterno che esagera (MCP / API)
1. Scenario **Normale**, poi premi **🤖 Agente esterno (MCP)**. Simula un agente che vuole comprare **10** caffè.
2. **Devi vedere:** in chat `🤖 L'agente «grok-shopping-bot» chiede di comprare per te` con la proposta.
3. Rispondi `si`. **Devi vedere:** il blocco per `importo 189.00 oltre il limite per ordine del mandato (60 EUR)`.

## 9. Prova e contestazione
1. Fai il test 1 (ordine normale).
2. Nel pannello Ordini premi **⚖️ Contesta**. **Devi vedere:** `RESPINTA`, con tutti i controlli ✅. L'utente aveva davvero autorizzato.
3. Premi **🧾 Prova**: si apre il JSON firmato della prova di autorizzazione.
4. Premi **✂️ Manometti registro**. **Devi vedere:** il badge di integrità diventa **rosso**.
5. Premi di nuovo **⚖️ Contesta**. **Devi vedere:** `ACCOLTA`, con "registro integro" ❌.

---

## 10. Controlli dal vivo (facoltativo, serve internet)
Nel file `.env` imposta:
```
VIES_MODE=live
CRTSH_MODE=live
```
Riavvia il secondo PowerShell (backend), poi rifai il test 1.
- Se VIES risponde, il pannello KYM mostra `(VIES live)` accanto alla P.IVA.
- Se crt.sh risponde, mostra `(crt.sh live)` accanto all'età del sito.
- Se non rispondono, nel terminale compare `[kym] ... non raggiungibile` e si torna ai dati simulati: **la demo funziona lo stesso**.

Attenzione: le P.IVA dei negozi di prova sono inventate. Con VIES live il negozio vero potrebbe risultare "non valido". Se succede, **in demo tenete `VIES_MODE=mock`**.

---

## Se qualcosa non va
| Problema | Soluzione |
|---|---|
| `uvicorn non riconosciuto` | usa `python -m uvicorn ...` |
| `address already in use` / porta occupata | c'è già un server aperto: chiudi l'altra finestra PowerShell o premi Ctrl+C |
| la chat non risponde | controlla che **tutte e due** le finestre siano attive (8001 **e** 8000) |
| dati strani dopo tanti test | premi **Reset** |
| errore rosso in PowerShell | copia le ultime 20 righe e mandale |
| la pagina sembra senza grafica | ricarica con Ctrl+F5: la grafica è nel file `dashboard/kym.css`, non serve internet |
