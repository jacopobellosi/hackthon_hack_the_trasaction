# Proposta: `merchant_attestation` — estensione KYM per l'Agentic Commerce Protocol

**Stato:** bozza per Hack the Transaction, 5/12/2026. Implementata in questo repo (`merchant/app.py`, `backend/app/kym.py`).

## Problema
ACP verifica le credenziali di pagamento e, con i protocolli delle reti (Visa Trusted Agent Protocol, Web Bot Auth), l'**agente**. Non esiste un modo standard con cui il **negozio** dimostri all'agente di essere chi dice di essere e di essere affidabile. Il sito ACP stesso indica che i meccanismi di discovery dei merchant sono ancora in costruzione; ogni piattaforma fa il proprio onboarding, una volta sola. Mastercard (white paper "Trust for agentic commerce", settembre 2026) elenca Know Your Merchant tra i pilastri necessari.

## Proposta
1. **Chiave sul dominio.** Il negozio pubblica `https://<dominio>/.well-known/acp.json` con l'endpoint di checkout e la chiave pubblica con cui firma le risposte. Il checkout firmato è così legato al dominio, non solo a un URL.
2. **Attestazione KYM nel checkout.** La risposta di `POST /checkout_sessions` include:
   ```json
   "merchant_attestation": {
     "payload": {
       "type": "kym_attestation/v1",
       "issued": "2026-12-05",
       "merchant_id": "torrefazione-aurora",
       "domain": "torrefazione-aurora.it",
       "legal_name": "Torrefazione Aurora Srl",
       "decision": "proceed",
       "risk": 0,
       "checks": [{"label": "partita IVA", "ok": true, "detail": "..."}, "..."],
       "reputation": {"score": 98, "paid_orders": 1843, "disputes_upheld": 6}
     },
     "signature": "<Ed25519 dell'emittente KYM>"
   }
   ```
3. **Verifica lato agente**, prima del pagamento: firma dell'emittente valida, `merchant_id` coerente col checkout, emessa da meno di 24 ore, esito `proceed`. Altrimenti l'agente chiede conferma all'utente o rifiuta.
4. **Emittenti multipli.** Qualunque emittente (PSP, rete, servizio indipendente) può rilasciare attestazioni; l'agente decide di quali fidarsi, come per i certificati TLS.

## Cosa controlla un'attestazione KYM
Identità (P.IVA su VIES, P.IVA in homepage coerente, età del sito dai log dei certificati, dominio sosia, IBAN intestato alla stessa ragione sociale, chiave sul dominio) e reputazione (solo pagamenti verificati ed esiti di contestazioni). L'onestà del singolo checkout (costi fantasma, prodotto sostituito, sovrapprezzo) la verifica l'agente confrontando offerta e checkout firmato.

## Perché reciproca
Oggi: l'agente si presenta al negozio (Know Your Agent). Con questa estensione: anche il negozio si presenta all'agente (Know Your Merchant). Fiducia nei due sensi, nello stesso protocollo aperto.
