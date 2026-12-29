# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-29 19:33 (PC Casa — **spacchettamento `GEMINI.md` + specifica Sync cifrato v2 completati**)
- **Stato operativo:** **`v0.1.4` CHIUSA, COLLAUDATA SU `DEV 8766`, COMMITTATA, TAGGATA (`v0.1.4`) E PUSHATA SU `fix/v0.1.4`**
- **Branch attivo:** `fix/v0.1.4`
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB)*
- **Stato test & qualità:** `84/84` pytest verdi (incluso guardiano `tests/test_frontend_form_a11y.py`) · `Ruff`: OK · JS frontend: OK (`node --check`) · licenze: `0` GPL/AGPL (`certifi` MPL 2.0) · **⚠️ `pip-audit`: `pillow 13.0.0` → `CVE-2026-137940` (nessuna fix version pubblicata)**
- **Server DEV (`8766`):** **spento** per chiusura sessione. DB `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV` (`23` doc, `PLICO_21_27_test_4.pdf`) e reale `ArchivioDocumentiPro` (`34` doc) **esportati su Dropbox in 2 sottocartelle separate**:
  - `Z:\Lavoro Dropbox\AVR\AVR DOCUMENTI\DB_CONDIVISO_ARCHIVIO_DOCUMENTI\PRODUZIONE` (`34` doc, `115` file, `v0.1.4 / schema v6`)
  - `Z:\Lavoro Dropbox\AVR\AVR DOCUMENTI\DB_CONDIVISO_ARCHIVIO_DOCUMENTI\TEST_DEV` (`23` doc, `65` file, `v0.1.4 / schema v6`)
  - *(Vecchio snapshot `v0.1.0` da `18` doc lasciato intatto nella radice come backup storico.)*
- **Modello consigliato per prossimo blocco (PC Casa):**
  - **`Gemini Helium (XHigh)`** per progettare e implementare il nucleo crittografico/trasporto Sync Zero-Knowledge (`backend/storage/sync/` + test di sicurezza).
  - **`Gemini Helium (Medium)`** per aprire branch `fix/v0.1.5` e implementare `MIG-14` + pagine continuazione `0` righe + coerenza `#48`.
  - **`Gemini Helium (High)`** per audit `pillow CVE-2026-137940` e revisione finale post-Sync.

---

## ✅ Chiuso / Diagnosi fatta (2026-12-29)
- **Spacchettamento `GEMINI.md` & Specifica Sync Cifrato v2 (PC Casa, post-audit *Avvocato del Diavolo*):**
  - `GEMINI.md` snellito da `16.613 B` → **`7.492 B` (`-55%`)** mantenendo intatte Regole 1–12 di progetto e aggiungendo sintesi esecutiva **Gate `AUTORIZZO` monouso**, **`--dry-run` di default**, precisazione `[✓]` (escluse azioni distruttive/privacy/allegati esterni), distinzione patch `x.y.Z` vs minor `x.Y.0` nel Quality Gate, dipendenze esplicite/VEX e rigenerazione `mappa_moduli.md`/`cruscotto_note.html` a chiusura release.
  - Creata cartella `docs/governance/`: `regole_sviluppo_standard.md`, `flusso_rilascio_e_sessioni.md`, `template_STATO_CORRENTE.md` *(base riusabile per futuro Kit Standard Progetti; `c:\Sviluppo\Rapportini\GEMINI.md` fuori workspace non letto direttamente — recepiti principi `AUTORIZZO` monouso e `--dry-run`)*.
  - Blindata `docs/specifica_sync_cifrato.md` (v2): schema 2 livelli **`KEK → DEK`** (`Argon2id` 1 sola volta + `HKDF` per file; `cryptography 51.0.1` già nel `.venv` include `Argon2id`), magic `ADPS` + **`AAD` obbligatorio**, **`manifest_mac` HMAC + anti-rollback `sync_meta`**, **`blob_id = HMAC-SHA256` opaco**, allowlist **`db_content_hash`**, Recovery Key Base32 con checksum + `key_check`, `env` (`PROD`/`DEV`), `ARCHIVIO_PORT`, GC sicura blob e refactor `sync_manager.py` (`488` righe) in `backend/storage/sync/`.
- **Nuova Specifica Globale & Pulizia Cartelle (PC Casa):**
  - Salvata nota marketing/sicurezza **`COM-36`** in `docs/idee_e_promemoria.md` (Sync Zero-Knowledge: scelta cliente **Recovery Key 256-bit** vs **Passphrase lunga `Argon2id`**, nessuna password salvata dal produttore).
  - Creata specifica globale multi-progetto **`docs/specifica_sync_cifrato.md`** (schema cartelle PC `PROD`/`DEV`, `AES-256-GCM`, interfaccia `SyncTransport` pronta per futuro `LAN_SERVER`, 5 stati di allineamento senza falsi conflitti, mini-cruscotto UI).
  - Rimossa cartella vuota residua `%LOCALAPPDATA%\ArchivioDocumentiPro\archivio_pdf` (`ArchivioDocumentiPro_App` verificata come installazione Inno Setup attiva e lasciata intatta).
  - Create su Dropbox (`D:\Lavoro Dropbox\` a casa; `Z:\Lavoro Dropbox\` in ufficio) le cartelle standard vuote **`SyncApps\ArchivioDocumentiPro\PROD`** e **`DEV`** *(Dropbox Business con **366 gg** di recupero)*.
  - *Nota operativa in fase di sviluppo:* continuare a usare `DB_CONDIVISO_ARCHIVIO_DOCUMENTI\{PRODUZIONE, TEST_DEV}` finché il nuovo Sync cifrato non sarà implementato e collaudato su `DEV`.
- **Patch `v0.1.4` completata e rilasciata (`84/84` pytest, `Ruff` OK, `JS_CHECK_OK`):**
  - `backend/api/upload_routes.py`: template matching e `record_template_outcome` per singolo documento (zero contaminazione cross-fornitore su plichi misti).
  - `backend/pipeline/pdf_splitter.py`: split pagina-per-pagina esteso ai PDF `MISTO` in modalità `AUTO`.
  - `backend/pipeline/prompts.py`: aggiunta regola `10) COMPLETEZZA RIGHE` anti-troncamento.
  - `backend/pipeline/scan_quality.py`: nomi parti leggibili ` - Parte X di Y (pag. a-b).pdf`.
  - `frontend/js/app.js`: fix drag & drop (`dragenter`, `dropEffect`, reset `#dragOverlay` su `blur`/`focus`/`visibilitychange`/`Escape`) + polling adattivo (`2,5s` attivo, `15s` inattivo, fermo a scheda nascosta).
  - `frontend/js/views/inbox_view.js`: bottone `Metti in coda in attesa` con `AI: OFF` + guardia uscita/refresh su precontrollo.
  - `frontend/js/views/settings_view.js`, `document_detail_view.js`, `theme.css`, `ui_helpers.js`: popup chiave AI snello + redirect `/ingresso`, nota inline *Reset Archivio*, preset **`Contrasto pannelli (Scuro)`** (`Morbido · Standard · Alto contrasto`), normalizzati tutti i 10 campi senza `id`/`name`, aggiunto `username` hidden su `#apiKeyForm` e test guardiano permanente `tests/test_frontend_form_a11y.py`.
  - `GEMINI.md`: aggiunte regole nome completo del modello/agente + standard campi form (`test_frontend_form_a11y.py`).
  - `docs/idee_e_promemoria.md`: salvati `DEV-09` (`plico_X_Y_test_Z`) e `MIG-14` (`Ferma coda`, `Togli`, chiarezza Precontrollo, barra % reale + cronometro secondi).
  - `docs/registro_tempi_dati.json`: registrata spesa privata `Licenza software Hu_Mic Client (spesa privata)` (`22,00 €`).
- **Collaudi reali superati su `DEV 8766`:**
  - **`PLICO_9_9_test_5.pdf` (`PL-20261229-1401-DF54`):** **`9/9`** distinti (`7 OK`, `1 DDT CIECO` Wurth, `1 DA_REVISIONARE` MEF, **`0 SQUADRATURE`**), `9/9` `tpl=None`, `Bricoman` **`21` righe** (`244,86 €` vs `244,88 €`), `QUA.D.R.A.` **`7` righe**.
  - **`PLICO_21_27_test_4.pdf` (`PL-20261229-1414-BADB`):** **`2/2` job `COMPLETATO`**, contaminazione `Comoli` **azzerata** (solo i `7` DDT Comoli con `tpl=1`, tutti gli altri `16` doc con `tpl=None`). Righe esplose: `Comoli 26PR005232` `1→3` (`8,01 €` `OK`), `Comoli 26PR003372` `1→16` (`calc=398,80 €`), `Pancani 26/10254` `1→33` (`679,37 €`), `Comoli 26SE322853` `1→13`, `Comoli 26SE199820` `1→4`, `Comoli 26SE199708` `1→22`, `QUA.D.R.A. 1270` `1→4`.
  - **Smoke test browser:** `/impostazioni` e `/ingresso` con `0` errori JS, zero spam `/api/queue` a riposo, contrasto Dark verificato.

---

## ⏳ Da fare ora (nuova chat / prossimo accesso in Ufficio)
1. **Allineamento PC Ufficio (dopo `git pull` su `fix/v0.1.4`):**
   - **Governance globale:** copiare **una sola volta** `docs\governance\GLOBAL_GEMINI.md` → `C:\Users\franc\.gemini\GEMINI.md` *(sta fuori da Git: appena apri la chat in Ufficio, l'assistente ti guiderà passo-passo per sistemarla)*.
   - In **Impostazioni → Sync** puntare una sola volta:
   - app reale (`8765`) → `...\DB_CONDIVISO_ARCHIVIO_DOCUMENTI\PRODUZIONE` → *Importa da Sync*;
   - app prova (`DEV 8766`) → `...\DB_CONDIVIO_ARCHIVIO_DOCUMENTI\TEST_DEV` → *Importa da Sync*.
2. **Sistemazione Sync Cifrato (`docs/specifica_sync_cifrato.md` v2):**
   - **Step A (proposta immediata):** aggiungere `cryptography` esplicita in `requirements.txt`, `ARCHIVIO_PORT` / `ARCHIVIO_ENV` in `backend/config.py`, creare `backend/storage/sync/` (`crypto.py`, `transport.py`, `state.py`, `manager.py` + `tests/test_sync_crypto.py` e test trasporto/stato) senza toccare ancora `PROD`.
   - **Step B:** collegare rotte/UI (`settings_routes.py`, wizard `1→2→3` + mini-cruscotto 5 stati) e tool migrazione `--dry-run` da `DB_CONDIVISO` → `SyncApps\ArchivioDocumentiPro\{DEV, PROD}`.
3. **Aprire `v0.1.5` (branch dedicato):**
   - `MIG-14`: `⏹ Ferma coda` (stop cooperativo), `🗑️ Togli` su righe `IN_CODA`, chiarezza stato *Precontrollo pronto — in attesa di conferma* vs *Coda in attesa* + contrasto `Annulla`/`Avvia elaborazione`, barra avanzamento con **% reale pagine/file + cronometro secondi** sulla singola chiamata AI.
   - **2 rifiniture reali emerse da `PLICO_21_27_test_4.pdf`:** pagine di continuazione a **`0` righe** con stesso `fornitore + numero_ddt` ma `tipo`/`data` diversi (`#34/#35` Pancani `26/10254`, `#50/#51` Hilti `258825576`); coerenza `#48` (`22` righe a `0,0 €` → `OK` anziché `DDT CIECO`).
4. **Verifiche esterne ancora aperte per Quality Gate `v0.1.1`:** `TC-02`/`TC-03` (antivirus `.exe`) e `TC-50` (Sync reale Dropbox 2 PC).
5. **Kit Emergenza & Allineamento GitHub:** aggiornare/gestire `dev/kit_emergenza_pc/03_backup_emergenza.bat` in linea con il nuovo schema cartelle e committare/pushare su GitHub i documenti locali modificati (`GEMINI.md`, `docs/governance/`, `docs/specifica_sync_cifrato.md`, `docs/idee_e_promemoria.md`, `STATO_CORRENTE.md`).
6. **Audit & Sicurezza:** valutare `pillow 13.0.0` (`CVE-2026-137940`) con classificazione VEX + audit profondo del codice.

---

## ❓ Decisioni aperte
1. Per **sistemare ora il Sync**, vuoi partire subito dallo **Step A (nucleo `backend/storage/sync/` + `requirements.txt` + `config.py` + test automatici)** su un nuovo branch dedicato `feat/sync-cifrato` (oppure `fix/v0.1.5`), oppure prima committare il blocco governance/specifiche?
2. Confermi se preferisci mantenere anche **solo per transizione** la lettura del vecchio Sync in chiaro finché non avremo collaudato `SyncApps\ArchivioDocumentiPro\DEV` sui 2 PC?
