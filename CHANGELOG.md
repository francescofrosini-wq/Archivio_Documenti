# Changelog — Archivio Documenti Pro

Tutte le modifiche rilevanti del progetto vengono annotate qui in italiano chiaro, seguendo il versionamento semantico (`MAJOR.MINOR.PATCH`) a partire da `v0.0.0`.

---

## [0.1.0] — 2026-12-26 (Fase 1 — Core Modulare, Scrematura Locale, Multi-Finestra, Sync 2 PC e Installer Unico)
### Aggiunto
- **Architettura modulare con nomi pertinenti:** separazione pulita in `backend/` (`api/`, `domain/`, `pipeline/`, `storage/`), `frontend/` (`css/`, `js/views/`), `tests/`, `installer/` e `docs/`, senza numeri di versione nei nomi dei file. Versione unica letta da `backend/version.py`.
- **Scrematura e ordinamento locale prima di Gemini Flash (Regola 5):**
  - Controllo integrità PDF (rifiuto file vuoti, corrotti, non PDF, cifrati/password o oltre 25 MB).
  - Deduplicazione `SHA-256` contro database, intra-lotto e su ogni singola pagina/sottogruppo dei plichi scansionati.
  - Filtro di pertinenza locale che blocca testi palesemente estranei preservando sempre le scansioni prive di testo estraibile.
  - Estrazione data locale e ordinamento cronologico dal più vecchio al più recente prima dell'invio a Gemini Flash.
  - Coda lavori persistente su SQLite (`job_queue`) con retry errori e ripristino automatico al riavvio.
- **Motore contabile deterministico (Regole 1–4):**
  - Conversione divisori `/10../10000` in `moltiplicatore` e azzeramento sconti fantasma/IVA (conservando gli sconti reali verificati).
  - Validazione deterministica di `codice_bobina` (solo numerico e univoco per riga articolo, scarto automatico codici imballo/collo tipo `AB12345`).
  - Squadratura `0.05 EUR` con precedenza rigorosa di `imponibile` su `totale_dichiarato`.
  - Divieto assoluto di fallback automatico su `DDT` (default sempre `DA_REVISIONARE`).
- **Nuova interfaccia web multi-finestra:** sidebar persistente con indirizzi URL dedicati (`/ingresso`, `/documenti`, `/documenti/{id}`, `/riconciliazione`, `/fornitori`, `/regole`, `/impostazioni`), apertura in nuova scheda/finestra (`↗`), filtri indipendenti per finestra (`sessionStorage`), sincronizzazione in tempo reale tra finestre dello stesso PC (`BroadcastChannel`) e banner `#detailMotivo` ad alta evidenza (`⛔`/`⚠️`).
- **Sync sicuro tra 2 PC su reti diverse:** snapshot verificati `SHA-256` in cartella cloud condivisa, controllo compatibilità schema/versione, rilevazione conflitti, merge automatico di regole/template locali e **rimozione garantita dei segreti DPAPI** dallo snapshot condiviso.
- **File unico di installazione/aggiornamento Windows:** script `installer/build_installer.ps1` che genera `dist/Installa_ArchivioDocumentiPro_v0.1.0.cmd` (aggiorna solo il programma senza toccare dati aziendali o Sync) e guida operativa in `docs/guida_ufficio.md`.
- **Rete di sicurezza automatica:** 16 test automatici locali (zero consumo API) su regole contabili, migrazioni DB, scrematura/ordinamento, DPAPI, Sync 2 PC e API/multi-finestra.

### Corretto
- Risolto bug DPAPI ereditato da v3.1.6 (`c_byte` con segno → `c_ubyte` con tipi espliciti 64-bit) che faceva fallire silenziosamente la cifratura Windows delle chiavi API.
- Aggiornati i modelli predefiniti Gemini ai nomi ufficiali reali (`gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-2.0-flash`, `gemini-2.5-pro`) con auto-discovery di emergenza su `404`.
- Rimossi i vecchi file con nomi sporchi da download `v3.1.6` dal branch `sviluppo-v0` (restano archiviati nel tag `v0.0.0-archivio-v3.1.6`).

---

## [0.0.0] — 2026-12-26 (Fase 0 — Fondamenta e Rete di Sicurezza)
### Aggiunto
- Creato checkpoint di sicurezza Git (`v0.0.0-archivio-v3.1.6`) per preservare intatto il prototipo originale `v3.1.6`.
- Aperto il branch dedicato `sviluppo-v0` per la rifondazione ordinata del programma.
- Definito il nuovo contratto operativo in `GEMINI.md`, la roadmap completa (`docs/roadmap.md`) e il registro di coda (`CODA_LAVORI.md`).
