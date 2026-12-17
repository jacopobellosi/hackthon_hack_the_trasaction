# Demo per CRIF: come prepararla e farla girare

Obiettivo: una demo che non si rompe e che mostra cosa farebbe KYM nel pilota (revisione assistita di 30-50 merchant).

## 1. Chiavi e limiti

Nel file `demo/backend/.env`:

```
OPENROUTER_API_KEY=...      # caricate 10 $ una volta: i modelli :free passano da 50 a 1.000 richieste/giorno
TAVILY_API_KEY=...          # 1.000 crediti/mese gratis, ricerca basic = 1 credito
GOOGLE_SAFE_BROWSING_KEY=...
URLHAUS_AUTH_KEY=...
```

## 2. Cache e riserva

Ogni scan completato viene salvato in `demo/backend/.cache/scans/` (cartella ignorata da git).

- **Replay:** se rifate lo stesso URL entro 24 ore, il risultato arriva dalla cache, con gli stessi eventi di uno scan vero e un avviso "Results from the scan of …". Il pulsante **Run a fresh scan** forza uno scan nuovo.
- **Riserva:** se in uno scan nuovo un check va in errore (quota finita, servizio giù, timeout) e c'è un risultato vero di uno scan precedente, viene mostrato quello, con la data in cui è stato osservato.
- Le scansioni con IBAN non vengono mai salvate.

Impostazioni: `SCAN_CACHE_DIR` (vuoto = niente cache), `SCAN_CACHE_TTL_S` (default 86400; 0 = solo riserva, mai replay).

**Prima della call:** lanciate il batch sui domini che mostrerete (punto 4). Così la cache è calda e ogni demo risponde subito anche se le API cadono.

## 3. Da dove viene ogni risultato

Ogni check mostra un'etichetta:

| Etichetta | Significato |
|---|---|
| Observed | Letto direttamente da una fonte: registro, DNS, certificato, la pagina, una blacklist |
| Inferred | Un modello AI ha letto fonti web ed estratto il dato, con citazione |
| Simulated | Dati demo, non una fonte reale (es. la banca mock per l'IBAN) |
| No data | Il check non ha avuto dati; escluso dal punteggio |

È la distinzione "osservato / dedotto / mancante / simulato" che il concept di Algoritmica chiede di misurare nel pilota.

## 4. Scan batch con CSV

```
cd demo/backend
uv run python -m app.batch merchants.txt -o report.csv
```

`merchants.txt`: un dominio per riga, con un'etichetta facoltativa dell'analista dopo la virgola:

```
# merchant, etichetta (facoltativa)
www.esempio-legittimo.it, legit
negozio-sospetto.shop, fraud
```

Il CSV (si apre in Excel) ha per ogni merchant: punteggio, esito (`proceed` / `confirm_with_user` / `do_not_pay`), i 3 problemi principali, quanti check sono observed / inferred / simulated / missing, tempo di scan e una colonna per check. Accanto viene scritto un JSON con i report completi. Alla fine il terminale stampa una tabella "etichetta dell'analista × giudizio KYM".

Opzioni: `--concurrency 2` (non alzatelo con i piani gratuiti), `--fresh` (ignora la cache).

**Consiglio per lunedì:** preparate 20-30 merchant italiani reali, metà affidabili e metà segnalati come truffe (avvisi AGCM, Polizia Postale, liste pubbliche), e portate il CSV. I siti truffa chiudono in fretta: lanciate il batch pochi giorni prima, così la cache conserva i risultati anche se il sito sparisce.

## 5. Prompt injection nascosta

Nuovo check **Hidden instructions for AI agents** (deterministico, nessuna API). Cerca istruzioni per gli agenti AI nascoste in: elementi nascosti via CSS (anche testo bianco su bianco o fuori schermo), commenti HTML, meta tag, attributi, JSON-LD, caratteri Unicode invisibili e `/llms.txt`. Se le trova: fail con punteggio massimo 20.

Pagina di prova: `/demo-shops/hidden-injection` (c'è anche `/demo-shops/clean`). In locale scansionate `http://127.0.0.1:8000/demo-shops/hidden-injection`. Sul sito pubblicato usate l'indirizzo del backend. Gli altri check in quel caso valutano il dominio che ospita la pagina: per la demo guardate solo il check injection.
