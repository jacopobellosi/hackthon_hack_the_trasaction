# Piano della giornata (3 persone)

| Ora | Cosa |
|---|---|
| 10:30–11:00 | Tutti: clonare, `pip install -r requirements.txt`, far girare i 4 scenari in locale |
| 11:00–13:00 | Ognuno sul proprio blocco (sotto) |
| 13:00–14:00 | Pranzo + integrazione |
| 14:00–15:00 | Rifinitura e bug fixing. **Alle 15:00 stop alle funzionalità** |
| 15:00–15:40 | 3 prove complete della demo, video di riserva registrato |
| 15:45 | Consegna (repo **pubblico**!) |

## Persona A — Banca e pagamenti (OBP)
- Account sulla sandbox OBP, consumer key, DirectLogin funzionante.
- Creare conto utente + conti merchant (`aurora-merchant-account`, ecc.) o aggiornare `data/merchant_registry.json` con conti veri della sandbox.
- Verificare/correggere gli endpoint in `backend/app/obp.py` e passare a `OBP_MODE=live`.
- Bonus: leggere i movimenti OBP in `history.py` per riconoscere gli acquisti ricorrenti anche dalla banca.

## Persona B — Agente e sicurezza
- Chiave Anthropic nel `.env`, verificare `llm.py` (frasi diverse, quantità, "come la settimana scorsa").
- Bot Telegram (`@BotFather` → token → `python -m backend.app.telegram_bot`).
- Rifinire `policy.py`: messaggi chiari, eventuale controllo LLM aggiuntivo sul testo del merchant (solo come classificatore, mai come istruzione).

## Persona C — Demo, UI e pitch
- Rifinire `dashboard/index.html` (è quello che vede la giuria).
- Slide: problema → demo → come gestiamo fiducia/sicurezza → roadmap. Max 4 slide.
- Possedere il copione `docs/demo-script.md` e cronometrare (7 minuti totali incluse domande!).
