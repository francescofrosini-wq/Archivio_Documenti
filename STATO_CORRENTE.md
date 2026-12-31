# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-31)*
- **Branch / Commit:** `feat/sync-cifrato` / `769719ec6b6284a0c6103eefc887bd66b7402afc` *(allineato a `origin/feat/sync-cifrato`; codice pulito, aggiornato solo questo memo)*
- **Azioni extra fuori Git:**
  1. **Su `PC Ufficio`:** dopo `git pull`, eseguire `--verifica` (anti-downgrade) → backup `.bak` → **`AUTORIZZO`** → copiare `docs\governance\GLOBAL_GEMINI.md` (`2026-12-30.2`) in `%USERPROFILE%\.gemini\GEMINI.md` → `--verifica` (`exit 0`).

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-31 06:36` (`CASA` — **Chiusi in locale tutti gli 8 punti `🟡 MEDIO` di codice + test rafforzati emersi dal ricontrollo `COM-21` delta: `191 passed`, `Ruff` pulito, `JS 17/17 OK`; pronto per commit/push e collaudo `DEV 8766`**)
- **Branch attivo:** `feat/sync-cifrato` (`HEAD=769719ec6b6284a0c6103eefc887bd66b7402afc`, pushato su `origin/feat/sync-cifrato`)
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Quota / Semaforo:** **`VERDE` (mirato)** *(letta da screenshot `2026-12-31 06:17`: Gemini sett. **`35%`** rinnovo `1g 16h`, 5h **`100%`**; Claude/GPT sett. **`37%`** rinnovo `3g 13h`, 5h **`100%`**; `Enable AI credit overages` **spento** — ok sviluppo e audit mirato `COM-21` delta; prudenza su ricerche estese)*
- **Stato test & qualità:** **`191 passed, 1 warning`** (`32.85s`) · **`Ruff`: All checks passed!** · **`check_frontend_js.py`: 17/17 OK** *(da ultima esecuzione `2026-12-31 06:36`)* · **Governance `2026-12-30.2`: `CONGELATA`.**
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (Low)`** *(commit/push + collaudo reale guidato `DEV 8766`)* oppure **`Gemini Helium (XHigh)`** *(solo se si vuole un ricontrollo `COM-21` delta sul nuovo commit prima del merge/`v0.2.0`)*

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-31`)
- **Micro-patch dei 9 `🟡 MEDIO` (committata e pushata in `769719e` su `origin/feat/sync-cifrato`):**
  - **`N1` (`manager.py`):** rimosso `local_state.last_revision == 0 or` (ora richiede `local_state.last_revision > 0`) e rimosso `and not recovering_mismatch` dal ricontrollo anti-race pre-publish.
  - **`N2` (`manager.py`, `manager_import.py`):** esteso `try/except (TransportError, sqlite3.Error, OSError, RuntimeError, ValueError)` a `snapshot_exists`, hash DB/file, backup preventivo, export regole, `create_sanitized_db_and_hash`, `tmp_plain.write_bytes` e salvataggio stato post-import.
  - **`N3` (`bundle.py`, `manager_import.py`, `manager_maintenance.py`):** introdotti `_restore_db_from_backup` e `CommitMergeError` — se il merge fallisce dopo `src_staged.backup(dst_live)` viene ripristinato anche il DB live dal backup preventivo con messaggio veritiero.
  - **`N4` (`transport.py`, `manager.py`):** aggiunto `delete_snapshot()` e rimozione best-effort di `sync_snapshot.enc` se il **primo** export fallisce prima di `write_manifest`.
  - **`N-B1` (`upload_routes.py`):** `_release_sync_worker()` rilancia `start_queue_worker_if_needed()` se `_WORKER_RERUN_REQUESTED` è attivo, stop non richiesto e ci sono job `in_coda`.
  - **`N-B2` (`sync_session.py`, `sync_routes.py`):** introdotti `get_cached_vault_epoch()` e `run_if_cache_unchanged()`; `/init`, `/link`, `/unlock` e `/rotate` controllano atomicamente `folder`/`epoch` prima di scrivere cache RAM, `local_sync_state` o segreto DPAPI.
  - **`N-B3` (`scan_quality.py`):** inclusi `PA`/`RGBa` su sfondo bianco, fix reale bug Pillow su `im.point` (niente `float(v)` simbolico) e su `I;16L`/`I;16B`/`I;16N` (conversione a `I` prima di `point`), gestione `F` uniforme `0.0`/`1.0`, range `[0.001, 0.01]` senza min-max stretching distruttivo, sanitizzazione `NaN`/`Inf` con `get_flattened_data()`.
  - **`C-M2` (`dev/migrate_legacy_sync.py`):** introdotto `_is_link_or_junction()` (`is_symlink()` + `is_junction()`) su `source_dir`, `target_dir`, DB, manifest, `archivio_documenti/` e ogni file interno (incluse verifiche anti-TOCTOU).
  - **`C-M4` (`sync_encrypted_templates.js`, `sync_encrypted_panel.js`):** mappato `"ERRORE_RETE"` in `describeEncryptedSyncState` (anche nel `catch` iniziale) e preservati `vault_id`, `kdf_mode`, `remote_revision`, `remote_created_at_utc` nel `catch` di `reloadPanel`.
  - **4 nuovi test mirati verdi:** `test_n1_n2_n3_n4_resilience_fixes`, `test_nb2_epoch_guards_link_unlock_and_rotate`, `test_nb1_release_sync_worker_reruns_pending_jobs`, `test_nb3_scan_quality_alpha_float_nan_and_16bit_variants` + test `is_junction` in `test_migrate_legacy_sync.py`.
- **Verifica automatica completa:** `pytest` `191 passed, 1 warning` · `Ruff` pulito · `check_frontend_js.py` `17/17 OK` · `--controllo-segreti` `exit 0`.
- **Patch degli 8 punti `🟡 MEDIO` emersi da `COM-21` delta (applicata in locale con `AUTORIZZO`, NON ancora committata):**
  - `scan_quality.py`: scansione `F` via `array('f')` + `bytearray` immune al bug `getextrema()` sui `NaN` e a bassa RAM.
  - `state.py`: `save_local_sync_state()` in transazione SQLite unica atomica.
  - `sync_routes.py`: `/init` protegge `save_local_sync_state()` restituendo sempre `recovery_key` con warning; `/link` intercetta errori DB con HTTP 500 pulito.
  - `transport.py` + `manager.py`: `prune_history()` incapsula `OSError` in `TransportError`; `save_local_sync_state()` post-export protetto con messaggio onesto (`published=True`).
  - `manager_helpers.py` + `manager_import.py` + `manager_maintenance.py`: `_rollback_applied_files()` ritorna `bool` e i messaggi segnalano chiaramente se un PDF aperto impedisce il ripristino.
  - `upload_routes.py`: `get_queue_counts()` protetto in `finally:`; `request_queue_stop()` azzera rerun; `_preserve_stop=True` e opzioni worker preservate.
  - `sync_encrypted_panel.js`: `st.folder` preservato nel `catch` di `reloadPanel` (mantiene `folderDirty`), guardia contro scollegamento silenzioso durante `ERRORE_RETE` iniziale, `err?.message`.
  - `dev/migrate_legacy_sync.py`: anti-TOCTOU post-`getpass` su sottocartelle intermedie di `archivio_documenti/` e su `target_dir` (link/junction + ancora vuota).
  - Rafforzati i 5 file di test (`test_resource_limits.py`, `test_queue_stop_and_progress.py`, `test_migrate_legacy_sync.py`, `test_sync_api.py`, `test_sync_transport_state.py`).
- **Precedente `COM-21` su `233670d`:** `3/3 VALIDO` (`0 🔴 CRITICO`, `9 🟡 MEDIO` poi patchati in `769719e`) — [COM-21_ricontrollo_233670d.md](file:///C:/Users/franc/.gemini/antigravity/brain/37b280b6-b70c-47db-8396-b2aacfe3bcd2/COM-21_ricontrollo_233670d.md).
- **Ricontrollo `COM-21` delta su `233670d..769719e` (`2026-12-31 06:30`):** `0 🔴 CRITICO`; `N1`/`N3`/`N4` chiusi, `N2`/`N-B1`/`N-B2`/`N-B3`/`C-M2`/`C-M4` parziali (`8` punti codice + gap test `🟡 MEDIO`) — [COM-21_delta_233670d_769719e.md](file:///C:/Users/franc/.gemini/antigravity/brain/75c9e748-f7dd-460e-a9ed-c68c20c10dfc/COM-21_delta_233670d_769719e.md). *(Nota verifica meccanica: `17/17` file letti interi e `gemini-helium-xhigh` su `19/19` + `12/12` turni; exit `INVALIDO` dello script solo per `run_command` sola-lettura usati per `git diff`/probe Pillow.)*

---

## ⏳ Da fare ora
1. **Commit + Push** su `origin/feat/sync-cifrato` dei 16 file patchati (+ scelta se includere i 5 file di chiusura sessione del `31/12` `01:06`).
2. **Fascia `11:00–12:30`:** **collaudo reale `DEV 8766`** (Sync cifrato + errore rete UI) — poi pomeriggio `14:00–18:30` merge `v0.1.4` e avvio `V02-01` FatturaPA XML/P7M.

---

## ❓ Decisioni aperte
1. Vuoi fare subito **`git commit` + `git push`** su `feat/sync-cifrato` (previo **`AUTORIZZO`** su un'anteprima con solo i 16 file codice/test oppure anche i file di chiusura sessione)?
2. Siamo pronti a passare alle `11:00` al **collaudo reale `DEV 8766`** (`Gemini Helium (Low)`)?
