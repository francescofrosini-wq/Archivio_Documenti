# Changelog — Archivio Documenti Pro

Tutte le modifiche rilevanti del progetto vengono annotate qui in italiano chiaro, seguendo il versionamento semantico (`MAJOR.MINOR.PATCH`) a partire da `v0.0.0`.

---

## [0.1.5] — 2026-12-31 (Sync Cifrato Zero-Knowledge 2 PC & Base Lettore Locale FatturaPA XML/P7M)
### Aggiunto e migliorato
- **Sync 2 PC Cifrato End-to-End *Zero-Knowledge* (`COM-36`):** nuovo canale cifrato (`AES-256-GCM`, `Argon2id`/`HKDF`, `AAD` vincolante, recovery key 256-bit, controllo anti-rollback manifest/schema, protezione RAM/DPAPI e pannello dedicato in `/impostazioni` con blocchi anti-sovrapposizione percorsi). Collaudato dal vivo su `DEV 8766` (`CASA ↔ UFFICIO`) e blindato con doppio audit indipendente `COM-21`.
- **Base Lettore Locale FatturaPA XML/P7M (`V02-01`):** importazione locale a costo AI `0 €` di fatture `.xml`/`.p7m` (testata, righe, IVA, squadratura `0,00 €`), abilitazione upload `.xml`/`.p7m` nel frontend e scarto locale `FileMetadati` SDI.
- **Qualità e ambiente Windows:** convertito `installer/setup_venv.bat` in `CRLF` (`test_windows_batch_safety.py`), aggiunti test di resilienza/concorrenza/limiti risorse (`201 passed`) e aggiornate note strategiche/collaudo in `docs/idee_e_promemoria.md`.

---

## [0.1.4] — 2026-12-29 (Reset, Sync Multi-PC, Chiave AI in Ingresso, Codice Plico & Fix Smart Merge Multi-Pagina)
### Corretto e migliorato
- **Reset Archivio più chiaro e completo:** pulisce anche `document_snapshots`, usa `withBusy` e `try/catch` con toast d'errore esplicito, ricarica la tabella log dopo il reset e avvisa che i PDF già archiviati su disco e la cartella Sync condivisa restano intatti.
- **Sync 2 PC (Casa ↔ Ufficio):** `resolve_archived_path()` riconverte i percorsi provenienti dall'altro PC dopo l'ultimo segmento `archivio_documenti` (mantenendo intatta la protezione anti path-traversal); `SYNC_COMPLETED` aggiorna le viste aperte rispettando `beforeLeaveGuard` per non perdere modifiche non salvate.
- **Chiave Gemini AI mancante & rilancio 1-clic:** banner evidente in *Ingresso* quando manca la chiave; i PDF caricati restano in coda (`IN_CODA`) senza fallire tutti i tentativi; al salvataggio della chiave viene pulita la cache di sessione dei modelli (`clear_session_model_caches()`) e proposta la conferma 1-clic **`▶ Avvia elaborazione ora`** (`POST /api/queue/start-ready`) che riprende solo job `IN_CODA` ed errori di chiave Gemini mancante (lasciando fermi eventuali altri errori).
- **Codice univoco plico (`PL-YYYYMMDD-HHMM-XXXX`):** salvato in `job_queue.batch_id` e in `documenti.extra_json` (zero migrazioni DB) e mostrato in *Ingresso / Coda*, nella copia riepilogo e nei dettagli tecnici del documento.
- **Fix critico Smart Merge multi-pagina intra-plico:** quando pagina 1 di un DDT nello stesso plico viene salvata con `stato = "OK"`, le pagine successive con lo stesso `batch_id` vengono ora fuse regolarmente senza perdita di righe; resta invariato il blocco di sicurezza per documenti chiusi con lucchetto (`locked_at`) o provenienti da altri plichi/giri.
- **Fix critico template su plichi multi-fornitore & completezza righe:** abbinamento `template_usato_id` e statistiche `record_template_outcome` spostati **per singolo documento estratto** (azzerando la contaminazione cross-fornitore Comoli → Pancani/Utensilferramenta/QUA.D.R.A./Hilti); split pagina-per-pagina esteso ai PDF `MISTO` in modalità `AUTO`; aggiunta regola esplicita `10) COMPLETEZZA RIGHE` anti-troncamento nel prompt e nomi parti leggibili (` - Parte 1 di 2 (pag. 1-25).pdf`).
- **UI/UX, drag & drop, polling e standard form automatici:** fix drag & drop (`dragenter`, `dropEffect`, reset `#dragOverlay` su `blur`/`focus`/`visibilitychange`/`Escape`); polling adattivo (`2,5s` attivo / `15s` inattivo / fermo a scheda nascosta); bottone precontrollo `Metti in coda in attesa` con `AI: OFF` + guardia uscita/refresh; popup chiave AI snello con redirect automatico su `/ingresso` (con controllo modifiche non salvate); nota inline *Reset Archivio*; selettore **`Contrasto pannelli (Scuro)`** (`Morbido · Standard · Alto contrasto`) con `BroadcastChannel`; normalizzati tutti i 10 campi senza `id`/`name`, aggiunto campo `username` nascosto su `#apiKeyForm` e introdotto il test guardiano permanente `tests/test_frontend_form_a11y.py` (`84/84` test verdi).

---

## [0.1.3] — 2026-12-29 (Blindatura Audit Indipendente: Sync, Regole 1–5, Coda, API & UI)
### Corretto e blindato
- **Dati, Sync 2 PC & Cestino (`m006`, `SCHEMA_VERSION = 6`):**
  - Snapshot Sync ripulito fisicamente con `PRAGMA secure_delete = ON` e `VACUUM` (zero residui di chiavi/segreti locali nella freelist SQLite esportata in cloud).
  - Merge Template in Sync Import aggiornato per includere la `variante` (nessuna perdita silenziosa di varianti locali).
  - `sync_manager.py`: rifiuto import senza `sync_manifest.json` o `db_sha256`; rilevamento conflitti esteso al file `-wal`; scritture JSON/file atomiche (`.tmp` + `os.replace`); migrazioni e ripristino segreti eseguiti in staging prima di toccare il DB live; verifica anti-traversal sui file importati; esclusi documenti nel Cestino da `documents_count`.
  - Migrazione `m006`: sostituito vincolo globale `UNIQUE` su `documenti.ddt_key` con indice `UNIQUE` parziale sui soli documenti attivi (`deleted_at` vuoto), eliminando il crash ricaricando un PDF cestinato; `merge_orphan_into_document` ora usa soft-delete recuperabile dal Cestino.
  - `file_archive.py`: `move_archived_file` protetto da controllo collisioni SHA-256 + suffisso; `safe_slug` filtra i nomi riservati Windows (`CON`, `NUL`, `COM1..9`, `LPT1..9`).
  - `database.py` & `runner.py`: backup atomici con `PRAGMA integrity_check`; migrazioni rebuild eseguite in transazione esplicita `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK` con `PRAGMA foreign_key_check`.
  - `secrets_dpapi.py`: su Windows rimosso il downgrade silenzioso a Base64 (`b64:`) in caso di errore DPAPI.
- **Regole Inviolabili 1–5, Dominio Contabile & Coda Lavori:**
  - **Regola 4:** `upload_routes.py` ora passa `evidenza_trasporto` e `is_scan`; rimosso ogni fallback cieco residuo su `DDT` per scansioni prive di riferimenti di trasporto.
  - **Regola 1:** se uno sconto fantasma viene azzerato, `prezzo_netto` sporco viene ignorato; preservato lo sconto reale `100%` (omaggio) quando `prezzo_netto == 0`; guardie anti-IVA/anti-divisore estese agli sconti composti (es. `5+22`).
  - **Regola 2:** Smart Merge deduplica `codice_bobina` tra pagine fuse dello stesso documento.
  - **Regola 3:** `compute_squaring` e somma Smart Merge convertiti a `Decimal` / `ROUND_HALF_UP`.
  - **Regola 5:** plichi `MISTO` con pagine prive di testo protetti dallo scarto locale; split `AUTO` esteso a plichi prevalentemente scansionati; ordine cronologico `doc_date_local` nel claim globale.
  - **Coda & Gemini:** riavvio automatico worker all'avvio server se ci sono job recuperati `IN_CODA`; claim atomico `BEGIN IMMEDIATE`; limite `max_attempts=3` anti-loop; guardia di stato su `discard_job_from_queue`; gestione 404/429/quota anche in `propose_template_from_pdf`; applicazione automatica regola **Comoli/METEL** ai nuovi documenti quando attiva sul template; `DDT` senza righe marcato `DA_REVISIONARE`.
  - **Normalizzazione `Destinatario`:** alias brevi (2–3 caratteri) controllati solo su parola intera (mai substring su ragioni sociali di terzi).
- **API, Sicurezza Locale, UI & Installer Antivirus-Safe:**
  - `security.py` + `api.js` + `server.py`: validazione esatta `Origin` (`127.0.0.1` / `localhost`), verifica `Sec-Fetch-Site` e token sessione `X-Local-Token` obbligatorio su mutazioni dal browser.
  - `documents_routes.py`: `locked_at` verificato atomicamente nella `WHERE` (`HTTP 423` su race condition); blocco `stato="OK"` se `tipo_documento="DA_REVISIONARE"`; riuso `_to_optional_float` (`1.234,56`); protezione `try/except` su `PdfReader`; Export Excel con protezione Formula Injection ed esclusione `SCARTATO`.
  - `document_detail_view.js`: preservato `righe.note` ad ogni `Salva`; modalità "TUTTO MAIUSCOLO" solo visuale (CSS) senza alterare il DB; `Salva e prossimo` controlla che lo stato sia effettivamente `OK`.
  - `pdf_viewer.js`, `app.js`, `settings_view.js`, `formatters.js`: fix race condition in `mountPdfViewer` e reload errori espliciti; `navigate()` ritorna booleano su guardie modifiche non salvate; conferma prima di rimuovere API Key vuota; `roundHalfUp` corretto su notazione scientifica.
  - `avvia.bat` & `installer/`: rimosso polling `PowerShell -WindowStyle Hidden` + `TcpClient` (apertura browser gestita in Python); supporto `/SILENT` senza `pause` e verifica esito `setup_venv.bat` in Inno Setup.

---

## [0.1.2] — 2026-12-28 (Collaudo Edge Dark, Lucchetto 🔒, Undo 3 Livelli, PDF.js Offline, Comoli METEL & Localizzazione)
### Aggiunto
- **Dominio, Estrazione & Contabilità (`m005`, `SCHEMA_VERSION = 5`):**
  - Regola 4 estesa alle scansioni OCR tramite campo validato deterministicamente `evidenza_trasporto`.
  - Rilevazione deterministica `DDT CIECO` anche quando imponibile/totale dichiarato valgono `0,00`.
  - Pulizia riferimenti `Collo ...` dalla descrizione spostati nelle `note` della riga articolo.
  - Regola **Comoli / METEL** (`AAABBBBBBBB` -> `codice_articolo` + `codice_fornitore`) configurabile per template fornitore con azione locale **`⚡ Riapplica METEL`** a costo AI zero e backup automatico.
  - Arrotondamento commerciale italiano **`Decimal` `ROUND_HALF_UP`** globale (`0,005 → 0,01`), opzioni arrotondamento per template (`TOTALE_RIGA` vs `NETTO_UNITARIO` 2/3/4 dec.), normalizzazione automatica `Destinatario` su ragione sociale aziendale (originale preservato in `extra_json`) e flag **`💳 Pagato al ritiro`**.
  - Griglia in Impostazioni per **Tipi Documento Secondari** (`CONTO_VISIONE`, `OFFERTA`, `PREVENTIVO`, `LISTINO`, `TRASFERIMENTO_INTERNO`, `ALLEGATO_COLLO`) con scelta `DA_REVISIONARE` / `ARCHIVIA` / `SCARTA`.
- **Lucchetto `🔒`, Undo `↩` a 3 Livelli & Navigazione Corretta:**
  - **Lucchetto trasversale:** chiusura documento con accettazione esplicita di note/mancanze residue e registrazione `locked_at` (sola lettura, blocco `PUT` con `423` e blocco Smart Merge); sblocco con `F2` / `Shift+F11` (profili *Stile Danea* e *Standard*); sezione critica Impostazioni (Azienda/Sync/Reset) protetta da lucchetto.
  - **Undo Liv. 1** (`↩ Annulla` / `Ctrl+Z` in scheda prima di salvare), **Undo Liv. 2** (snapshot automatici pre-`Salva`/`Rielabora`/`Unisci`, ultime 10 versioni ripristinabili) e **Undo Liv. 3** (**Cestino recuperabile** soft-delete `/cestino` con ripristino 1-clic e svuotamento solo con doppia conferma).
  - Inversione navigazione corretta: **`◀ Prec.`** decrementa ID, **`Succ. ▶`** incrementa ID, con avviso modifiche non salvate prima di uscire.
  - Modale **`❓ Guida rapida & Scorciatoie`** integrata nell'interfaccia e aggiornata in `docs/guida_ufficio.md`.
- **Nuovo Layout Scheda (Variante 4 + Barra Compatta Variante 3), PDF.js Locale & UI:**
  - Barra superiore su 1 riga con `⇄ Inverti PDF`, `◫ PDF` evidenziato e persistente, `Azioni ▾`, striscia riassuntiva compatta, 3 schede (`📋 Righe`, `🧾 Testata & Fiscale`, `🔧 Note & Correzioni`) e pannelli sinistro/destro alla **stessa altezza** con scroll interno indipendente.
  - Sidebar ancorabile / a scomparsa (`📌`) con data/ora compatta senza secondi (nascondibile).
  - Viewer **PDF.js 4.10.38 locale** (Apache 2.0, 100% offline, zero Node.js) in `frontend/vendor/pdfjs/`: manina trascinamento col clic premuto (`✋`), zoom `Ctrl+rotella`, rotazione `↻ 90°` al volo e header PDF su 1 sola riga.
  - Fix `dragOverlay` attivo solo su veri file trascinati (`Files`), scrollbar sottili coordinate coi temi Dark/Chiaro, colonna `Codice` larga + `Cod. Forn.`, tooltip e legenda sulle righe gialle con scarto, spunta *Dettagli tecnici* (spenta di default) e **4 preset Font Family** offline.
  - Fix Poka-Yoke: pulsante *Aggiungi alias* nascosto automaticamente quando il conflitto è su **P.IVA diversa**.
- **Profilo di Localizzazione per installazione:** Date (`GG/MM/AAAA`, `GG/MM/AA`, ISO, US), Numeri (`1.234,56`, CH, US + tastierino `.`/`,`) e stile testi (`Mantieni originale` vs `TUTTO MAIUSCOLO`) mantenendo ISO/numeri puri in SQLite, applicati anche all'export Excel.

---

## [0.1.1] — 2026-12-26 (Scansioni Reali, 35–50+ Template Multi-Tipo, Guardie Contabili, Unione Orfani & Comodità UI)
### Aggiunto
- **Livello 1 — Precontrollo Scansioni & Blocchi Grandi (zero consumo AI):**
  - Riconoscimento automatico `PDF nativo` / `Scansione` / `Misto` e scelta esplicita in *Ingresso* tra **📄 Documento singolo** e **📚 Plico scansionato**.
  - Controllo locale qualità/orientamento/fogli bianchi tramite `Pillow` (licenza `MIT-CMU`), con scarto automatico dei retro vuoti (`[✓] Scarta fogli bianchi`) e scelta per singola pagina scarsa tra *Scarta dal plico* e *Invia comunque a Gemini*.
  - Divisione automatica locale in sotto-blocchi ordinati per plichi oltre soglia (default 25 pagine / 15 MB), esclusione `/CreationDate` scanner sulle scansioni, pulsante **`▶ Forza invio a Gemini`** sulle righe filtrate e nuova regola **`SCARTA_IN_LOCALE`**.
- **Livello 2 — 35–50+ Template Multi-Tipo, Cambio Layout & Fondamenta `m003`:**
  - Migrazione SQLite `m003` (`SCHEMA_VERSION = 3`) con i 4 campi predisposti per futuro Sync incrementale/multi-postazione/multi-azienda (`record_uuid`, `updated_at`, `updated_by_device`, `azienda_id`), configurazione `modalita_rete` (`LOCAL_SINGLE` / `LOCAL_SYNC`) e campi `valuta`, `area_fiscale` (`IT` / `UE` / `EXTRA_UE`), `tasso_cambio`, `controvalore_eur` (nascosti per `EUR`), `qualita_scansione`, `nota_a_mano`.
  - Chiave template estesa (`Fornitore + Tipo Documento + Variante`), rimosso vecchio limite a 12 template, selezione a 2 velocità (tutti i template del fornitore su testo locale + 2° passaggio mirato con Flash su scansioni), scheda `🧩 Proponi Template` leggibile e modificabile senza JSON grezzo.
  - Autodifesa cambio layout: avviso dedicato con **`🔄 Riprova lettura libera (senza template)`**, **`🧩 Aggiorna / Crea Variante Template`** e badge salute **`⚠️ Layout forse cambiato`** dopo fallimenti consecutivi.
  - Interruttore opzionale in Impostazioni per il passaggio automatico a **Gemini PRO su `SQUADRATURA`** (spento di default).
- **Livello 3 — Guardie Matematiche, Regole su Scansioni & Trasparenza:**
  - Regole utente eseguite **anche dopo Gemini** (funzionano al 100% sulle scansioni), attivazione reale di `SET_DIVISORE` con verifica di coerenza e guardia moltiplicatore attiva anche partendo da `1.0` (incluso il caso combinato con aliquota IVA finita negli sconti).
  - Riquadro blu **`🔧 Correzioni automatiche applicate`** nel dettaglio documento e iconcina discreta `🔧` in elenco sui documenti `OK` sistemati automaticamente.
- **Livello 4 — Unione Orfani, Protezione `OK` & Revisione Rapida:**
  - Protezione Smart Merge sui documenti già confermati `OK` (blocca fusioni silenziose accidentali).
  - Pulsante **`🔗 Unisci`** con candidati ordinati per fornitore/data: unisce righe anti-duplicati, accoda i PDF in un unico file multipagina, ricalcola stato/totale ed elimina il documento orfano dopo conferma.
  - Navigazione rapida **`◀ Prec.`**, **`Succ. ▶`** e **`✅ Salva e prossimo da revisionare (N) ▶`**, più pulsante 1-clic **`➕ Aggiungi agli alias della mia azienda`** dentro il banner di intestatario non corrispondente.
- **Livello 5 — Bottoni `📋 Copia`, Filtri Log & Impostazioni in 4 Sezioni:**
  - Helper `📋 Copia` con conferma `✅ Copiato!` e fallback sicuro su `127.0.0.1` su **Diagnostica zero-segreti** (`/api/diagnostics`), **Log filtrati**, **Ingresso/Coda**, **Dettaglio Documento** e **Riconciliazione**.
  - Impostazioni riorganizzate in 4 sezioni (*Aspetto & UI* con dimensione carattere e densità tabelle sincronizzate tra finestre, *Comportamento AI & Scansioni* con avviso privacy Google Pay-As-You-Go, *Azienda & Sync 2 PC*, *Log & Diagnostica* con filtri `ERROR`/`WARN`/`INFO` e Modulo).
- **Rete di sicurezza automatica:** suite estesa a **37 test automatici locali** (zero consumo API), Ruff pulito, `pip-licenses` (zero GPL/AGPL), `pip-audit` e scansione anti-segreti.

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
