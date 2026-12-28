# Roadmap di Sviluppo — Archivio Documenti Pro (`v0.0.0` → `v1.0.0`)

Questa roadmap definisce l'architettura definitiva e le tappe progressive per trasformare il prototipo iniziale (`v3.1.6`, archiviato nel tag Git `v0.0.0-archivio-v3.1.6`) nel gestionale documentale completo **Archivio Documenti Pro v1.0.0**.

Ogni versione intermedia (`v0.1.0`, `v0.2.0`, ...) è un **rilascio completo, testato e utilizzabile** su entrambi i PC d'ufficio.

---

## 1. Principi Architetturali del Programma Finito

1. **Moduli piccoli e nomi parlanti (zero numeri di versione nei nomi file):**
   - `backend/`: motore FastAPI diviso in `api/`, `pipeline/`, `ingestion/`, `domain/`, `storage/`, `exports/`.
   - `frontend/`: interfaccia web nativa (HTML + CSS + JS ES Modules, nessuna dipendenza Node.js) divisa per vista e componenti riutilizzabili.
   - `tests/`: suite di test locali veloci e gratuiti (con AI simulata/mock) da eseguire prima di ogni rilascio.
   - `installer/`: generatore automatico del **file unico di installazione Windows** per installare o aggiornare i 2 PC in un clic.
   - `docs/`: roadmap e guide operative scritte in italiano chiaro.
2. **Versionamento semantico da zero (`MAJOR.MINOR.PATCH`):**
   - Unica fonte di verità in `backend/version.py`, letta automaticamente da server, interfaccia, manifest di sincronizzazione e installer.
3. **Lavoro Multi-Finestra (stile gestionale su più schede o più monitor):**
   - URL dedicati per ogni sezione e singolo oggetto (`/ingresso`, `/documenti`, `/documenti/42`, `/riconciliazione`, `/articoli`, `/cantieri`, `/cantieri/7`, `/offerte`, `/fornitori`, `/regole`, `/esportazioni`, `/impostazioni`).
   - Pulsante `↗` / clic centrale per aprire qualsiasi sezione o documento in una nuova scheda/finestra.
   - Filtri indipendenti per finestra + sincronizzazione istantanea tra finestre aperte sullo stesso PC tramite `BroadcastChannel`.
4. **Sync Sicuro tra 2 PC su Reti Diverse:**
   - Ogni PC lavora sul proprio SQLite WAL locale (`%LOCALAPPDATA%\ArchivioDocumentiPro`), mai aprendo il database direttamente dentro Dropbox/OneDrive.
   - La cartella Sync condivisa scambia snapshot verificati, PDF/XML, regole, template e un `sync_manifest.json` che controlla versione app, versione schema DB e possibili conflitti.
   - API Key Gemini e credenziali Email/PEC restano cifrate sul singolo PC tramite Windows DPAPI e non vengono mai esportate nella cartella Sync.

---

## 2. Piano delle Versioni

### `v0.0.0` — Fase 0: Fondamenta, Regole e Rete di Sicurezza Git *(Completata)*
- Tag Git `v0.0.0-archivio-v3.1.6` a protezione integrale del prototipo originale.
- Apertura del branch dedicato `sviluppo-v0`.
- Nuovo contratto operativo in `GEMINI.md`, coda operativa in `CODA_LAVORI.md`, `docs/roadmap.md` e `CHANGELOG.md`.

### `v0.1.0` — Fase 1: Core Modulare, Scrematura Locale, Gemini Flash, Multi-Finestra e Sync 2 PC
- **Backend modulare:** migrazione della logica solida da v3.1.6 (SQLite WAL, migrazioni numerate, DPAPI, Smart Merge, calcoli, regole con versioning, template fornitori).
- **Regole inviolabili blindate in codice:**
  - Divisori `/10../10000` solo in `moltiplicatore`, sconti `'0'` se vuoti o IVA (Regola 1).
  - `codice_bobina` solo numerico e univoco per riga, scarto codici collo tipo `AB12345` (Regola 2).
  - Tolleranza squadratura `0.05 EUR` con precedenza `imponibile` (Regola 3).
  - Divieto assoluto di fallback automatico su `DDT` (Regola 4).
- **Pipeline locale prima di Gemini Flash (Regola 5):**
  - Controllo integrità PDF (corrotti, cifrati, vuoti, dimensione).
  - Deduplicazione SHA-256 (DB, intra-lotto e sottogruppi/pagine).
  - Filtro pertinenza locale (lasciando passare le scansioni senza testo).
  - Estrazione data locale e ordinamento cronologico dal più vecchio al più recente.
  - Coda lavori persistente su SQLite (resiste a chiusura browser o cali di rete).
- **Invio Gemini Flash/Pro aggiornato:** modelli Google ufficiali reali + auto-discovery fallback.
- **UI Multi-Finestra:** sidebar persistente, URL dedicati, `↗` nuova scheda, `BroadcastChannel`, caricamento multiplo PDF, vista coda live, revisione affiancata PDF/righe con `#detailMotivo` ad alta evidenza.
- **Sync 2 PC & Installer unico:** manifest con controllo versione/conflitti + primo generatore di file unico di installazione Windows.

### `v0.2.0` — Fase 2: Ingressi Automatici (FatturaPA XML, Cartella Osservata, Email/PEC)
- **Lettore FatturaPA XML / P7M (100% locale, costo AI = 0):** estrazione esatta di testata, righe, IVA, scadenze e riferimenti DDT.
- **Cartella Osservata (*Watch Folder*):** monitoraggio automatico di una cartella locale (es. cartella scanner) con presa in carico e scrematura automatica.
- **Connettore Email / PEC (IMAP):** scaricamento controllato di allegati PDF/XML/P7M con filtri configurabili e password cifrate solo localmente (DPAPI, escluse dal Sync).

### `v0.3.0` — Fase 3: Riconciliazione Avanzata, Articoli, Storico Prezzi e Tracciabilità Bobine
- **Pagina Riconciliazione dedicata:** incrocio completo DDT ↔ Fatture (XML/PDF) ↔ Note di Credito ↔ Bolle di Reso ↔ Conti Visione con evidenza di quantità/prezzi discordanti e DDT scoperti.
- **Anagrafica Articoli & Storico Prezzi Fornitori:** storico automatico dei prezzi netti per fornitore nel tempo e avviso su aumenti anomali.
- **Tracciabilità Bobine:** registro dedicato per codice bobina numerico (fornitore, articolo, DDT di ingresso, quantità/metri, stato e reso bobina).

### `v0.4.0` — Fase 4: Gestione Cantieri / Commesse & Confronto Offerte / Listini
- **Gestione Cantieri / Commesse:** anagrafica cantieri (aperti/chiusi), associazione di interi DDT o singole righe/bobine a un cantiere (con proposta automatica dai riferimenti ordine/cantiere) e consuntivo costi per commessa.
- **Offerte, Preventivi e Listini Fornitori:** importazione e tabella di confronto prezzi netti tra fornitori diversi sullo stesso articolo.

### `v0.5.0` — Fase 5: Centro Esportazioni & Rifinitura Ufficio
- **Esportazioni avanzate:**
  - Excel multi-foglio formattato (Documenti, Righe, Bobine, Cantieri, Riconciliazione, Storico Prezzi).
  - CSV configurabili per gestionale o commercialista.
  - PDF riepilogativi pronti da stampare o inviare (scheda cantiere, riepilogo mensile, DDT senza fattura).
- **Rifinitura Sync 2 PC e guida ufficio:** controlli automatici di salute all'avvio/chiusura e guida operativa illustrata.
- **Scalabilità e Garanzie Commerciali Database (prima di `v1.0.0`):**
  - Target garantito Edizione Desktop (SQLite WAL, 1–2 PC): fino a **100.000 documenti / ~1,5 milioni di righe** (~15–20 anni per una PMI).
  - **Pulizia automatica tabella `logs`** (retention configurabile, es. ultimi 90 giorni / max righe) per evitare crescita inutile del file DB.
  - **Compressione ZIP** dello snapshot DB in Sync e backup locali (riduce peso e tempo upload del 70–80%).
  - **Paginazione lato server** (50–100 documenti/pagina) + indici mirati su `fornitore`, `numero_ddt`, `data_ddt`, `codice_articolo`.
  - Mantenere `backend/storage/` disaccoppiato dalla logica di dominio per consentire una futura **Edizione Server Multi-Utente (PostgreSQL)** per aziende con 3+ operatori simultanei.
- **Blindatura Sicurezza Applicativa (prima di `v1.0.0`):**
  - Rendere obbligatorio `X-Local-Token` su tutte le mutazioni in `backend/api/security.py` + validazione rigorosa header `Host` (`127.0.0.1` / `localhost`) contro attacchi *CSRF* e *DNS rebinding*.
  - Firma digitale Windows (*Code Signing OV/EV* o *Microsoft Artifact Signing*) sull'installer finale `.exe`.
- **Architettura Multi-Postazione e Rete (5 Scenari coperti senza server cloud nostri):**
  1. **1 PC Locale (`LOCAL_SINGLE`):** SQLite WAL su `127.0.0.1:8765` (già pronto).
  2. **2 PC su Reti Diverse a turni (`LOCAL_SYNC`):** Cartella Sync cloud del cliente + ZIP snapshot + `record_uuid` per futura fusione incrementale (già attivo).
  3. **2–4 PC nella stessa rete LAN (`LAN_SERVER` su SQLite):** PC Principale in ufficio + altri PC collegati via browser con login semplice utente/PIN.
  4. **5–20+ PC nella stessa rete LAN (`LAN_SERVER` su PostgreSQL):** stesso backend/UI con connettore PostgreSQL dentro `backend/storage/`.
  5. **2+ PC su Reti Diverse in simultanea:** modalità `LAN_SERVER` combinata con **VPN privata cifrata del cliente** (es. Tailscale / WireGuard — zero server cloud nostri, GDPR blindato, tempo reale vero) e/o Sync incrementale per record tramite `record_uuid` + `updated_at` + `updated_by_device` (+ predisposizione `azienda_id` per futuro multi-azienda).

### `T3-PREBETA` / `T4-BETA` — Preparazione e Beta Chiusa (5–10 Aziende)
- **Libreria iniziale `15–30` template ufficiali (`COM-13`, `COM-34`):** grossisti principali del settore pronti e protetti prima della Beta, con elaborazione locale + paracadute AI e condivisione *opt-in* disattivata di default (`COM-23`, `COM-34`).
- **Telemetria tecnica & Pannello Feedback in-app (`COM-33`):** architettura a 2 binari (metriche tecniche UE + ticket/feedback volontari) e Accordo di Beta Testing dedicato.
- **Paracadute Tester (`COM-29`, `COM-30`, `COM-32`):** controllo `PRAGMA integrity_check` con ripristino guidato DB corrotto, export log sanitizzato per assistenza, backup automatico pre-aggiornamento (`pre_vX.Y.Z`) e test `upgrade`/`uninstall` in Windows Sandbox.
- **Onboarding & Metriche Beta:** kit con 3 PDF demo di esempio (`OK`, `DDT CIECO`, `SQUADRATURA`) e contatore trasparente documenti elaborati *Locale vs AI*.
- **Kit Reclutamento Beta (`COM-35`):** focus su **elettrico/termoidraulico/ferramenta**, video demo **60–90s** (DDT reale → verifica → export Excel/CSV), mini-modulo candidatura **GDPR-safe** (contatto volontario + top 3 grossisti) e linguaggio positivo non promozionale (`COM-28`).

### `v1.0.0` — Rilascio Stabile di Produzione
- Collaudo completo end-to-end sui 2 PC con cartella Sync condivisa.
- Rilascio del pacchetto unico definitivo `ArchivioDocumenti_Setup_v1.0.0.exe` e chiusura del primo ciclo di sviluppo.
