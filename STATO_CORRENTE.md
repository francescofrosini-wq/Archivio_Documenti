# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `UFFICIO` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-31)*
- **Branch / Commit:** `feat/v0.2.0-fatturapa` / *(aggiornamento post-collaudo `DEV 8766` + 3 fix UI)* *(allineato a `origin/feat/v0.2.0-fatturapa`; partito da `sviluppo-v0` `3a44061` verde in CI, tag `v0.1.5` su `79b79b3`)*
- **Azioni extra fuori Git:** su `UFFICIO` allineati `C:\Users\franc\.gemini\GEMINI.md` alla `2026-12-31.1` (con backup `.bak`), Python `3.14.11` e Node.js LTS `26.15.1`. Su **`CASA`** al prossimo `git pull` eseguire `python dev/check_ambiente.py --verifica` + backup `.bak` + copia `GLOBAL_GEMINI.md` in `%USERPROFILE%\.gemini\GEMINI.md`.

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-31 18:07` (`UFFICIO` — **Collaudo reale `DEV 8766` `MIG-19..22` + 3 fix UI verdi (`pytest 204/204`, `17/17 JS`, `Ruff OK`) + Governance `2026-12-31.1`**)
- **Branch attivo:** `feat/v0.2.0-fatturapa`
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Quota / Semaforo:** **`🟢 VERDE` (mirato)** *(rilevazione `2026-12-31 16:24` — Gemini: settimanale `28% left` [reset `1d 6h`], 5h `88% left` [reset `2h 21m`]; Claude/GPT: settimanale `37% left` [reset `3d 3h`], 5h `100% left`; `Available AI credits: 4318`, overages OFF)*
- **Stato test & qualità (`UFFICIO` `2026-12-31 17:07`):** **`Ruff`: All checks passed!** · **`check_frontend_js.py`: 17/17 OK** · **`unittest`: `137/137 OK`** · **`pytest`: `204 passed, 1 warning`** (`30.31s`) · **`pip-licenses`: 0 GPL/AGPL** · **`pip-audit`: solo `pillow 13.0.0` (`CVE-2026-137940`, VEX `NON_SFRUTTABILE`)** · **Governance `2026-12-31.1`: `CONGELATA`** *(recepiti stop scelta modello pre-blocco, `DEROGA MODELLO ATTUALE [<HH:MM>]` e `DEV-11`)*.
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (Medium)`** *(o **`Gemini Hydrogen (Medium)`**)* per fix `CRLF` `setup_venv.bat` + collaudo inverso `DEV` (`UFFICIO → CASA`) e FatturaPA (`V02-01`).

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-31` pomeriggio — `UFFICIO`)
- **Collaudo reale `DEV 8766` `MIG-19..22` + 3 fix UI (`UFFICIO` `2026-12-31 18:06`):**
  - Verificati dal vivo `.zip` + XML + `FileMetadati` SDI a `0 €`, `5 Tab` + filtri combinati in `Archivio Documenti`, anteprima/stampa FatturaPA e `🧵 Bobina` condizionale nascosta su fatture.
  - Applicati e collaudati 3 fix UI: raggruppamento `📦 Pacchetto: <nome>.zip` con `✕` solo sul pacchetto e rimozione popup cambio scheda ([inbox_view.js](frontend/js/views/inbox_view.js)); salvataggio automatico modello anteprima FatturaPA ([settings_view.js](frontend/js/views/settings_view.js)); fix rilevamento tema Dark per anteprima FatturaPA ([document_detail_view.js](frontend/js/views/document_detail_view.js)).
  - Annotata in [specifica_v0.2.0_fatturapa.md](docs/specifiche/specifica_v0.2.0_fatturapa.md#L96) la differenziazione grafica del modello **Standard** rispetto al **Ministeriale** + rifinitura stampa.
- **Collaudo reale FatturaPA `.xml` + Sync inverso `UFFICIO → CASA` (`DEV 8766` — `2026-12-31` pomeriggio):**
  - Risolto blocco frontend che filtrava solo `.pdf` in [app.js](frontend/js/app.js) e [inbox_view.js](frontend/js/views/inbox_view.js) (`accept=".pdf,.xml,.p7m,..."`, `17/17` JS OK, `12 passed`).
  - Importata in locale a costo AI `0 €` FatturaPA `.xml` reale (`Doc #54` `CAPECCHI MASSIMILIANO` `2026/FE05332/10871`, `97,54 €` + `21,46 €` = `119,00 €`, `stato: OK`, `squadratura: 0.00 €`); file `FileMetadati` SDI scartati in locale senza chiamare AI.
  - Eseguito con successo al primo colpo **`⬆️ Invia modifiche`** (`UFFICIO → CASA`) su `/impostazioni`; server `DEV 8766` spento.
  - Annotati in [docs/idee_e_promemoria.md](docs/idee_e_promemoria.md) i riscontri reali **`MIG-19`..`MIG-22`** (supporto `.zip`, precontrollo incrementale + `FileMetadati`, anteprima/stampa XML affiancata, `In modifica` vs `OK` + `Bobina` condizionale + Tab `/documenti`).
- **Allineamento postazione `UFFICIO` completato (`exit 0`):**
  - Passaggio da `fix/v0.1.4` a `feat/sync-cifrato` (`0d7c4f0`).
  - Copiato `docs\governance\GLOBAL_GEMINI.md` (`2026-12-30.2`) in `%USERPROFILE%\.gemini\GEMINI.md` (con backup `.bak`), aggiornati Python (`3.14.11`) e Node.js LTS (`26.15.1`) → `check_ambiente.py --verifica` **`exit 0`**.
- **Collaudo reale `DEV 8766` riuscito (`CASA → UFFICIO`):**
  - Verifica Chrome senza errori JS su `/impostazioni`, `/ingresso`, `/documenti` ([recording.mp4](file:///C:/Users/franc/.gemini/antigravity/brain/e7f12057-10dd-47fc-a3e5-e1d5d8955181/recording.mp4)).
  - Verificati dal vivo i blocchi anti-sovrapposizione percorsi tra Sezione 4 (spostata su `...\TEST_DEV`) e Sezione 4b (`Z:\Lavoro Dropbox\SyncApps\ArchivioDocumentiPro\DEV`).
  - Sbloccato vault `DEV` (`c7a23d8d-...`, `RECOVERY_KEY_256` da RoboForm) e completato `⬇️ Ricevi aggiornamenti` → **`🟢 ALLINEATO`** (`revisione #1`, `23` documenti, `CASA-1a3e3adc` → `UFFICIO-bcf61727`).
  - Individuata la causa della barra rossa in Chrome che copriva le notifiche: estensione dismessa **`HTTPS Everywhere`**.

## ✅ Chiuso / Diagnosi fatta (`2026-12-31` mattina — `CASA`)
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
1. **Su `CASA` — Governance (`chiudi sessione` e `AUTORIZZO`):**
   - Rileggere la nota in `docs/idee_e_promemoria.md` sull'errore formale di chiusura sessione (mancata richiesta di `AUTORIZZO` + esecuzione `git commit`/`push` senza gate esplicito) e chiarire il protocollo esatto.
2. **Su `CASA` — Ripartenza riflessione commerciale canali ingresso (`V02-02` / `V02-03`):**
   - Valutare insieme: multi-Watch Folder, multi-Email/PEC, NAS/rete, chiavetta USB, eventuale bot/chat Telegram per foto DDT/scontrini/note cantiere.
3. **Su `CASA` (`DEV 8766`):** eseguire `git pull`, `python dev/check_ambiente.py --verifica` (più allineamento `GLOBAL_GEMINI.md` `2026-12-31.1` in `%USERPROFILE%\.gemini\GEMINI.md` con `.bak`), poi cliccare **`⬇️ Ricevi aggiornamenti`** su `/impostazioni` per verificare la ricezione della FatturaPA (`Doc #54`) inviata da `UFFICIO` (chiude `TC-50`).

---

## ❓ Decisioni aperte
1. Partiamo con **`V02-02` (*Watch Folder*)** o con il capitolo **Lucchetto & Stati**?
