# Guida: come provare la demo KYM in locale (Windows)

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

Poi apri **http://localhost:8000**. La porta 8001 è il negozio finto: lì `{"detail":"Not Found"}` è normale.

---

## Com'è fatta la schermata

| Zona | Cosa c'è |
|---|---|
| **In alto** | "Prima che il tuo agente AI paghi, verifichiamo il negozio." C'è il pulsante **🧩 Come si integra con ACP**, per le domande dei giudici, e **↺ Ricomincia**. |
| **A sinistra** | **8 casi d'uso**, divisi in 5 gruppi. Ogni caso dice cosa succede nella realtà e l'esito atteso. **Si clicca solo qui.** |
| **Al centro** | All'inizio il **problema** e la **soluzione** (le 3 domande). Quando clicchi un caso: il **percorso del pagamento** in 5 passi, che si illuminano uno dopo l'altro, poi l'**esito** grande, con la frase **"Senza KYM avresti…"**, e infine **cosa ha controllato KYM e perché**, con due schede: negozio e checkout. |
| **A destra** | Il **telefono dell'utente**: la chat con l'agente e la notifica della banca con il codice. Sotto c'è il **registro firmato**, con i pulsanti **Contesta** e **Manometti**. |

Ogni caso parte da zero da solo, quindi non serve premere Reset. Ogni caso dura 5-12 secondi.

---

## I casi e cosa devi vedere

| # | Caso (a sinistra) | Percorso | Esito al centro |
|---|---|---|---|
| 1 | ☕ **Riordino dal negozio di sempre** | 5 passi verdi | ✅ Pagato 18,90 €. Senza KYM: nessuna differenza, KYM è invisibile |
| 2 | 🎭 **L'agente trova un negozio clone** | si ferma al passo 2, "9 controlli falliti", il resto è grigio | ⛔ Il negozio non è reale. Senza KYM: 7,90 € a "Kevin Moreau" |
| 3 | 💸 **Costo nascosto nel checkout** | si ferma al passo 4 | ⛔ Il checkout non è quello che hai approvato. Le due colonne mostrano la riga rossa "➕ Costo servizio agente AI 6,90 €" |
| 4 | 🔄 **Prodotto sostituito** | si ferma al passo 4, ❌ "stesso prodotto" | ⛔ bloccato. La colonna del negozio mostra la miscela economica |
| 5 | 🦹 **Conto di destinazione dirottato** | si ferma al passo 4, ❌ "soldi al conto del negozio" | ⛔ bloccato. Senza KYM: soldi a "totally-legit-refunds-ltd" |
| 6 | 📈 **Il prezzo è salito del 30%** | il passo 5 diventa 🔐. Sul telefono arriva la notifica della banca con il codice, che l'utente scrive da solo | 🔐 Pagato 24,57 € dopo la conferma dell'utente |
| 7 | 📦 **Il prodotto è esaurito** | come il caso 6 | 🔐 Pagato 21,50 € per l'alternativa, dopo la conferma |
| 8 | 🤖 **Un altro agente esagera** | passi 1-4 verdi, ⛔ al pagamento | ⛔ Bloccato dai tuoi limiti: 189 € oltre il massimo di 60 € per ordine |

Nei passi 2 e 4, contrassegnati **KYM**, puoi cliccare per aprire la scheda dei controlli corrispondente.

## Prova e contestazione
1. Esegui il caso 1.
2. Premi **⚖️ Contesta l'ultimo ordine** (in basso a destra). Devi vedere **RESPINTA**, con tutti i controlli ✅.
3. Premi **✂️ Manometti**. Il badge del registro diventa rosso: "manomesso all'evento N".
4. Premi di nuovo **Contesta**. Devi vedere **ACCOLTA**, con ❌ su "registro integro".

## Chat libera
Nel telefono puoi anche scrivere tu all'agente, ad esempio `riordina il caffè come la settimana scorsa` e poi `si`. Il percorso al centro però si anima solo quando clicchi un caso.

---

## Ordine consigliato per la demo (circa 3 minuti)
1. Schermata iniziale: leggi il problema e le 3 domande (30 s).
2. Caso **☕**: "quando va tutto bene, KYM è invisibile" (20 s).
3. Caso **🎭**: il clone viene bloccato. Apri un paio di controlli e leggi il "perché" (40 s).
4. Caso **💸**: le due colonne affiancate, la riga rossa (30 s).
5. Caso **📈**: decide l'utente, con il codice della banca (20 s).
6. **🧩 Come si integra con ACP**: estensione conforme, pronta come SEP (30 s).

---

## Controlli dal vivo (facoltativo)
Nel file `.env` metti `VIES_MODE=live` e `CRTSH_MODE=live`, poi riavvia il backend. Le P.IVA dei negozi di prova sono inventate: se con VIES live il negozio vero risulta "non valido", **in demo tenete `VIES_MODE=mock`**.

## Se qualcosa non va
| Problema | Soluzione |
|---|---|
| `uvicorn non riconosciuto` | usa `python -m uvicorn ...` |
| porta occupata | chiudi l'altra finestra PowerShell o premi Ctrl+C |
| la pagina sembra vecchia o senza grafica | ricarica con **Ctrl+F5**: la grafica è in `dashboard/kym.css`, non serve internet |
| un caso non parte | aspetta che finisca quello in corso: si esegue un caso alla volta |
| errore rosso in PowerShell | copia le ultime 20 righe e mandale |
