# Copione demo — KYM: Know Your Merchant per agenti AI (5 min + 2 di domande)

**Una frase:** gli standard di oggi verificano l'agente e l'utente. Nessuno verifica il negozio che l'agente paga. KYM lo fa, in tre domande: il negozio è reale? il checkout è onesto? com'è andata agli altri?

Prima di iniziare: **Reset**, scheda **🤖 Agente AI**, scenario *Normale*.

**0:00 — Il problema (50s).** "ACP di Stripe e OpenAI ha reso facile far comprare un agente da qualunque negozio. Agenti e utenti si verificano già: Visa Trusted Agent Protocol, mandati, token. Ma chi verifica il negozio? Nessuno. Siti clone di negozi britannici sono finiti tra i consigli di ChatGPT; un agente ha comprato da un finto Walmart creato con un solo prompt. E i negozi veri che barano al checkout (costi aggiunti, prodotto sostituito) passano nel 97% dei casi agli strumenti antifrode di oggi (Agentic Commerce Bench, settembre 2026). Il chargeback poi lo paga qualcun altro."

**0:50 — Acquisto normale (40s).** "comprami il caffè come l'ultima volta". Nella proposta: **🔎 KYM 6/6** e reputazione 98/100. Pannello KYM: partita IVA valida, dominio di 12 anni, IBAN intestato alla stessa azienda, chiave ACP sul dominio. "si" → pagato.

**1:30 — Il negozio clone (60s) — scena chiave.** **🎭 Agente trova un negozio clone**: ChatGPT ha trovato lo stesso caffè a 7,90 € su *torrefazione-aur0ra.shop*. KYM: partita IVA non valida, dominio di 3 giorni che imita *torrefazione-aurora.it*, IBAN intestato a una persona fisica, nessuna chiave, nessuno storico → **bloccato prima ancora di chiedere all'utente**. "L'agente vedeva solo un prezzo basso. Noi vediamo chi c'è dietro."

**2:30 — Il negozio vero che bara (60s).** *Reset*, scenario **💸 Costo fantasma**. Stesso ordine, l'utente approva 18,90 €, al checkout compare "Costo servizio ordini via agente AI +6,90 €" → **bloccato**: "voce mai mostrata nell'offerta". Poi **🔄 Prodotto sostituito**: al checkout arriva la miscela economica → **bloccato**. "Il negozio è reale e firmato. Ma il checkout non è quello che l'utente ha approvato."

**3:30 — Registro aperto e prova (50s).** Pannello **🌐 Registro aperto**: reputazione costruita solo da pagamenti verificati e contestazioni, mai da recensioni; un negozio rischioso (SuperSconti, 6/100) viene bloccato. **⚖️ Contesta** sull'ordine della scena 1 → la prova firmata chiude la contestazione. "Ogni verifica rende più affidabile la successiva, per tutti gli agenti."

**4:00 — Know Your Payee (30s, opzionale).** Scheda **🏦 Bonifico** → 📞 *Finto operatore*: stesso motore, il beneficiario non è chi dice di essere → pausa + contatto fidato. "Agente o persona, la domanda è la stessa: chi riceve i soldi è chi dice di essere?"

**4:20 — Per qualunque agente, e una proposta per ACP (20s).** Mostrare `docs/acp-kym-extension.md`: il negozio presenta un'attestazione KYM firmata nel checkout, l'agente la verifica. "Oggi l'agente si presenta al negozio. Proponiamo che anche il negozio si presenti all'agente." "KYM è un server MCP e un'API: `verify_merchant` prima di proporre un negozio, `request_payment_authorization` prima di pagare. ChatGPT, Claude, Grok, il vostro bot."

**4:40 — Chiusura (20s).** "Know Your Customer esiste da trent'anni. Know Your Agent sta arrivando. Mancava Know Your Merchant. È il pezzo che rende ACP sicuro per chi compra."

## Domande probabili
- *Le piattaforme non verificano già i negozi?* → All'ingresso, una volta. Le pagine e i checkout cambiano dopo l'approvazione; noi controlliamo ogni transazione. E ACP è aperto: chiunque può esporre un checkout.
- *Da dove prendete i dati?* → VIES (registro IVA UE, pubblico), WHOIS per l'età del dominio, verifica del beneficiario sui bonifici, chiave ACP sul dominio, registro di pagamenti verificati.
- *Chi paga?* → PSP e piattaforme di agenti: meno chargeback e meno merchant fraudolenti nella rete.
- *Differenza con IntentLock/Cosign?* → Loro verificano agente e utente. Noi l'altro lato della transazione.
