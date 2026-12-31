# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-31)*
- **Branch / Commit:** `feat/sync-cifrato` / `233670d9b27906f8f88920b9c74885cd7a79689d` *(**modifiche locali NON ancora committate né pushate**: micro-patch 9 `🟡 MEDIO` + 4 nuovi test mirati, tutti verdi)*
- **Azioni extra fuori Git:**
  1. **Su `PC Ufficio`:** dopo commit/push da `CASA` e `git pull` su `PC Ufficio`, eseguire `--verifica` (anti-downgrade) → backup `.bak` → **`AUTORIZZO`** → copiare `docs\governance\GLOBAL_GEMINI.md` (`2026-12-30.2`) in `%USERPROFILE%\.gemini\GEMINI.md` → `--verifica` (`exit 0`).

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-31 00:59` (`CASA` — **Chiusi in locale tutti i 9 `🟡 MEDIO` residui del ricontrollo `COM-21` su `233670d`; in attesa di commit/push e decisione se fare breve verifica finale o collaudo reale**)
- **Branch attivo:** `feat/sync-cifrato` (base `HEAD=233670d9b27906f8f88920b9c74885cd7a79689d`, modifiche locali pronte per commit)
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Quota / Semaforo:** **`SCONOSCIUTO`** *(ultima lettura pre-ricontrollo `2026-12-31 00:43`: sett. **`32%`** rinnovo `1g 22h 2m`, 5h **`32%`** rinnovo `1h 46m` — poi eseguiti 3 subagent `XHigh` + questo micro-blocco; **richiedere screenshot fresco prima di eventuali audit/subagent `XHigh`**, tenere `Enable AI credit overages` spento)*
- **Stato test & qualità:** **`191 passed, 1 warning`** (`33.18s`) · **`Ruff`: All checks passed!** · **`check_frontend_js.py`: 17/17 OK** · **`--controllo-segreti`: `exit 0`** · **Governance `2026-12-30.2`: `CONGELATA`.**
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (Low)`** *(commit/push + collaudo reale guidato `DEV 8766`)* oppure **`Gemini Helium (XHigh)`** *(solo se si vuole un ricontrollo `COM-21` delta sul nuovo commit prima del merge/`v0.2.0`)*

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-31`)
- **Micro-patch dei 9 `🟡 MEDIO` (autorizzata con `AUTORIZZO`, in locale — da committare):**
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
- **Precedente `COM-21` su `233670d`:** `3/3 VALIDO` (`0 🔴 CRITICO`, `9 🟡 MEDIO` ora patchati in locale) — [COM-21_ricontrollo_233670d.md](file:///C:/Users/franc/.gemini/antigravity/brain/37b280b6-b70c-47db-8396-b2aacfe3bcd2/COM-21_ricontrollo_233670d.md).

---

## ⏳ Da fare ora
1. **Commit + Push** del blocco dei 9 `🟡 MEDIO` su `origin/feat/sync-cifrato` (previo **`AUTORIZZO`** o comando diretto utente).
2. **Su `PC Ufficio`:** `git pull`, aggiornamento sicuro `GLOBAL_GEMINI.md` (`2026-12-30.2`) e **collaudo reale `DEV 8766`** (eventuale micro-ricontrollo `COM-21` delta prima del merge/`v0.2.0` dopo screenshot quote fresco).

---

## ❓ Decisioni aperte
1. Vuoi autorizzare subito **`git commit` + `git push`** su `feat/sync-cifrato` (con `pytest 191 passed`, `Ruff`, `JS 17/17`, `segreti exit 0`)?
2. Dopo il push, preferisci passare direttamente al **collaudo reale `DEV 8766` su `PC Ufficio`** oppure eseguire prima un **screenshot quote + mini ricontrollo `COM-21` delta** sulle sole righe modificate (`Gemini Helium (XHigh)`)?
