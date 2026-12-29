# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-29 22:07 (PC Casa — **Step B1 blindato con *Avvocato del Diavolo***)
- **Stato operativo:** **Step A su `origin/feat/sync-cifrato` (`23dc7fb`) · Step B1 pronto e blindato in locale (NON ancora committato/pushato)** · `fix/v0.1.4` (`7b314fe`) e `sync_manager.py` legacy intatti
- **Branch attivo:** `feat/sync-cifrato` *(creato da `fix/v0.1.4`, tracking `origin/feat/sync-cifrato`)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Stato test & qualità:** **`113 passed in 25.04s`** *(84 precedenti + 29 nuovi; 1 `UserWarning` intenzionale del test ZIP duplicato)* · **`Ruff: All checks passed!`** · **⚠️ `pip-audit`:** non eseguibile senza rete in sandbox (`pillow 13.0.0` → `CVE-2026-137940` resta nota e aperta)
- **Server DEV (`8766`):** **spento**. DB `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV` e reale `ArchivioDocumentiPro` restano allineati agli export legacy su Dropbox (`DB_CONDIVISO_ARCHIVIO_DOCUMENTI\{PRODUZIONE, TEST_DEV}`).
- **Modello consigliato per la prossima chat:**
  - **`Gemini Helium (High)`** per commit/push Step B1 (su `AUTORIZZO`) + implementazione **Step B2** (UI wizard `1→2→3`, badge 5 stati in sidebar, script migrazione `--dry-run`, collaudo reale su `DEV 8766`).
  - **`Gemini Helium (Medium)`** se vuoi prima aprire `fix/v0.1.5` (`MIG-14` + rifiniture plichi).

---

## ✅ Chiuso / Diagnosi fatta (2026-12-29)
- **Step B1 Backend/API Sync Cifrato su `feat/sync-cifrato` (non ancora committato):**
  - `backend/storage/secrets_dpapi.py`: aggiunta chiave `sync_enc_folder` separata da `sync_folder` legacy + `set_sync_vault_secret()` / `get_sync_vault_secret()` strict (zero fallback plaintext su Windows/Linux; `vault_key` DEK resta **solo in RAM**).
  - `backend/storage/sync/bundle.py` (`226` righe): `create_sanitized_db_and_hash()` blocca DB mancante/vuoto; `collect_referenced_files(db_path=...)` legge da snapshot *point-in-time*.
  - `backend/storage/sync/manager.py` (`829` righe): `SYNC_OP_LOCK` anti-scrittura concorrente (`busy: True`), `check_encrypted_sync_status(deep=...)`, export *point-in-time* (DB staging prima → riferimenti file → blob → snapshot → history → manifest → `prune_history` per ultimo), gestione pulita `TransportError`/`VaultValidationError` in export, `restore_history_snapshot()` con `size_bytes`, backup regole e stato post-rollback reale (`evaluate_alignment`).
  - `backend/api/sync_routes.py` (`689` righe), `backend/server.py`, `backend/api/settings_routes.py`: rotte `/api/sync-enc/{status,folder,init,link,unlock,lock,export,import,rotate,gc,history,history/restore}` protette da `verify_local_mutation`; polling `/api/status` leggero (`deep=False`, cache TTL `45s`, stop auto-unlock falliti anti-DoS `Argon2id`); lock `_UNLOCK_LOCK` su unlock/link; guardia sovrapposizione cartelle (`legacy`, `data_root`, `PROJECT_ROOT`); conferma obbligatoria Recovery Key manuale; pulizia DPAPI su `remember_local=False` e avviso `dpapi_saved=False`; blocco cambio vault `409` finché `reset_local_link=False`.
  - `tests/test_sync_api.py`: test completi su DPAPI strict, coesistenza legacy, wizard `/init` & `/link`, cache anti-DoS `/api/status`, lock RAM/unlock/operazioni, rotazione `Recovery Key → Argon2id` + errori DPAPI, cambio vault con `reset_local_link`, `GC` dry-run, rollback `history/` (`AGGIORNAMENTO_DISPONIBILE`), `CONFLITTO_REALE`, ordine `write_manifest → prune_history` (**`113 passed`**, **`Ruff` pulito**).
  - **Debito tecnico noto B1:** `manager.py` (`829` righe) e `sync_routes.py` (`689` righe) superano il target `~350–400` righe (candidati a split prima del merge finale).
- **Step A Sync Cifrato Zero-Knowledge (`docs/specifica_sync_cifrato.md` v2) committato e pushato su `origin/feat/sync-cifrato` (`23dc7fb`):**
  - **File inclusi nel commit `23dc7fb`:** `requirements.txt` (`cryptography>=44.0.0`), `backend/config.py` (`get_port()` + `get_env()` con guardia `PROD`/`DEV`), `backend/storage/secrets_dpapi.py`, `backend/storage/sync/*`, `tests/test_sync_crypto.py`, `tests/test_sync_transport_state.py`.
  - **5 passaggi *Avvocato del Diavolo* eseguiti e chiusi** (110 test verdi al commit `23dc7fb`).
  - **Debito tecnico noto A:** `crypto.py` (`600` righe) e `state.py` (`531` righe) superano `~350–400` righe; in Python i `bytes` delle chiavi in RAM restano fino al GC; *tombstone* regole/template "zombie" rinviati a dopo Step B (zero migrazioni DB ora).
- **Sessione precedente già chiusa su `fix/v0.1.4` (`7b314fe`):** spacchettamento `GEMINI.md`, `docs/governance/`, specifica Sync v2, patch `v0.1.4` collaudata su `DEV 8766` (`PLICO_9_9_test_5.pdf`, `PLICO_21_27_test_4.pdf`) e export legacy separati su Dropbox (`PRODUZIONE`, `TEST_DEV`).

---

## ⏳ Da fare ora (alla ripresa con `ripartiamo`)
1. **Commit + push Step B1 su `feat/sync-cifrato`** (richiede `AUTORIZZO` esplicito sull'elenco file sopra).
2. **Step B2 Sync Cifrato (solo dopo anteprima + `AUTORIZZO`):**
   - pannello UI `frontend/js/views/sync_encrypted_panel.js` + wizard `1→2→3` (Recovery Key vs Passphrase, scheda stampabile locale `.html`, verifica `key_check`, spunta disattivata di default) + badge 5 stati in sidebar (`app.js`);
   - script migrazione una-tantum `dev/migrate_legacy_sync.py` con **`--dry-run` di default** verso `SyncApps\ArchivioDocumentiPro\{DEV, PROD}`;
   - rifiniture B1 (`restore_history_snapshot` state, eventuale split `manager.py`/`sync_routes.py`);
   - collaudo reale su `DEV` (`8766`) tra **2 PC** (`PC Casa` ↔ `PC Ufficio`).
3. **Allineamento PC Ufficio:** copiare una sola volta `docs\governance\GLOBAL_GEMINI.md` → `C:\Users\franc\.gemini\GEMINI.md` e verificare percorsi Dropbox `PRODUZIONE`/`TEST_DEV` finché il nuovo Sync non sarà attivo.
4. **Aprire `v0.1.5` (branch dedicato):** `MIG-14` (`Ferma coda`, `Togli`, chiarezza Precontrollo, barra % reale + cronometro secondi) + 2 rifiniture reali emerse da `PLICO_21_27_test_4.pdf` (pagine continuazione a `0` righe `#34/#35`, `#50/#51` e coerenza `#48`).
5. **Audit & verifiche esterne aperte:** `pip-audit` con rete su `requirements.txt` (`pillow 13.0.0 CVE-2026-137940` + verifica `cryptography`), `TC-02`/`TC-03` (antivirus `.exe`), `TC-50` (Sync 2 PC reale), Kit Emergenza `03_backup_emergenza.bat`.

---

## ❓ Decisioni aperte
1. Vuoi fare subito **commit + push** di **Step B1** su `feat/sync-cifrato` (con `AUTORIZZO`) e poi vedere l'anteprima di **Step B2** (UI wizard `1→2→3` + migrazione `--dry-run`)?
2. Vuoi spezzare `manager.py` (`802` righe) e `sync_routes.py` (`539` righe) prima del merge finale o subito dopo il collaudo UI in B2?
