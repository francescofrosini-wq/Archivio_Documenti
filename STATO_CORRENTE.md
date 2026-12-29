# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-29 21:45 (PC Casa — **Step A Sync cifrato blindato col 4° passaggio *Avvocato del Diavolo***)
- **Stato operativo:** **Step A Sync cifrato pronto sul branch `feat/sync-cifrato` (NON ancora committato/pushato)** · `fix/v0.1.4` (`7b314fe`) e `sync_manager.py` legacy intatti
- **Branch attivo:** `feat/sync-cifrato` *(creato da `fix/v0.1.4`)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Stato test & qualità:** **`110 passed in 16.22s`** *(84 precedenti + 26 nuovi; 1 `UserWarning` intenzionale del test ZIP duplicato)* · **`Ruff: All checks passed!`** · **⚠️ `pip-audit`:** non eseguibile senza rete in sandbox (`pillow 13.0.0` → `CVE-2026-137940` resta nota e aperta)
- **Server DEV (`8766`):** **spento**. DB `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV` e reale `ArchivioDocumentiPro` restano allineati agli export legacy su Dropbox (`DB_CONDIVISO_ARCHIVIO_DOCUMENTI\{PRODUZIONE, TEST_DEV}`).
- **Modello consigliato per la prossima chat:**
  - **`Gemini Helium (High)`** per commit/push Step A (su `AUTORIZZO`) + progettazione e implementazione **Step B** (rotte `settings_routes.py`, wizard `1→2→3`, mini-cruscotto UI 5 stati e migrazione `--dry-run`).
  - **`Gemini Helium (Medium)`** se vuoi prima aprire `fix/v0.1.5` (`MIG-14` + rifiniture plichi).

---

## ✅ Chiuso / Diagnosi fatta (2026-12-29)
- **Step A Sync Cifrato Zero-Knowledge (`docs/specifica_sync_cifrato.md` v2) su `feat/sync-cifrato` (non ancora committato):**
  - **File modificati:** `requirements.txt` (`cryptography>=44.0.0`), `backend/config.py` (`get_port()` + `get_env()` con guardia `PROD`/`DEV`), `backend/storage/secrets_dpapi.py` (`sync_vault_secret_enc` DPAPI + chiavi `sync_last_*` escluse dall'export).
  - **Nuovo package `backend/storage/sync/`:**
    - `crypto.py` (`600` righe): `KEK → DEK`, `Argon2id` con cap anti-DoS + `kdf_params` in `AAD`, passphrase senza spazi esterni e con entropia minima (`>=6` char distinti), rifiuto `kdf_params` non vuoti in `RECOVERY_KEY_256`, limiti max campi Base64/`app_id`, `encrypt_file`/`decrypt_file` con `write_bytes_atomic`, `AES-256-GCM` (`ADPS` v1 + `AAD`), `blob_id`/`manifest_mac` HMAC, rotazione chiave senza ricifrare blob, Recovery Key Base32 da **56 char esatti con checksum 24-bit** (zero bit di padding silenziosi).
    - `transport.py` (`376` righe): `SyncTransport` + `FolderTransport` atomico (`fsync` + retry `PermissionError`/`WinError 5,32,33`, tetti max JSON `256 KiB` vault / `1 MiB` manifest, anti-path-traversal, pulizia `.tmp` orfani, `history/` ordinata per prefisso revisione `r######_`, `\d{6,10}`, immune da `mtime` Dropbox).
    - `state.py` (`531` righe): `db_content_hash` canonico su allowlist esplicita (URI SQLite `.as_uri()` per path `#`/`?`/`%`, JSON canonizzato per `extra_json`/`snapshot_json`, `pdf_path` relativo, `template_usato_key` stabile, `allow_nan=False`, float non finiti normalizzati) + confronto deterministico nei 5 stati incluso blocco cambio `vault_id`, validazione stretta `schema_version`/`revision` interi positivi e aggancio iniziale obbligatorio su PC mai collegato (anche se DB vuoto coincide).
    - `bundle.py` (`216` righe): `create_sanitized_db_and_hash()` (`secure_delete + DELETE + VACUUM` + hash sullo stesso file), ZIP anti-slip (`len(names) == 2`, tetto `snapshot.db` `1 GiB`), `prepare_staged_db()` (solo staging, zero scritture live) + `commit_staged_db_and_merge()`.
    - `manager.py` (`631` righe): `sync_meta` dentro `sync_snapshot.enc` con match completo (`schema_version`, `app_version`, `blobs_count`, `size_bytes`), rifiuto `rel_path` `..`/assoluti/nomi riservati Windows/punti finali e collisione directory, validazione `schema_version`/`revision` interi positivi, gestione pulita `TransportError`/`VaultValidationError`/`IntegrityError` in import/export, ordine sicuro import (*`prepare_staged_db` prima → backup e allegati poi → commit DB*), stato post-migrazione (`< SCHEMA_VERSION`) e post-import fedele (`DA_INVIARE` se regole/template locali preservati), GC sicura con check `snapshot_sha256` e `snapshot_id` (`dry_run=True` + finestra grazia `24h`).
    - `__init__.py` (`83` righe): export puliti del package.
  - **Nuovi test:** `tests/test_sync_crypto.py` e `tests/test_sync_transport_state.py` (`26` nuovi test totali; **`110 passed`**).
  - **4 passaggi *Avvocato del Diavolo* eseguiti e chiusi** (inclusi ordine sicuro import, `vault_id`, PC nuovo DB vuoto, eccezioni trasporto/blob mancanti, nomi riservati Windows, URI `#`/`%`, JSON canonico, `sync_meta` completo, `CONFLITTO_REALE` E2E, `allow_rollback=True` valido e GC `history/`-only).
  - **Debito tecnico / fuori scope noto:** `crypto.py` (`600`), `manager.py` (`631`) e `state.py` (`531`) superano la soglia indicativa di `~350–400` righe; in Python i `bytes` delle chiavi in RAM restano fino al GC; *tombstone* regole/template "zombie" rinviati a dopo Step B (zero migrazioni DB ora); `unprotect_secret` legacy in `secrets_dpapi.py` da blindare su `sync_vault_secret_enc` in Step B.
- **Sessione precedente già chiusa su `fix/v0.1.4` (`7b314fe`):** spacchettamento `GEMINI.md`, `docs/governance/`, specifica Sync v2, patch `v0.1.4` collaudata su `DEV 8766` (`PLICO_9_9_test_5.pdf`, `PLICO_21_27_test_4.pdf`) e export legacy separati su Dropbox (`PRODUZIONE`, `TEST_DEV`).

---

## ⏳ Da fare ora (alla ripresa con `ripartiamo`)
1. **Commit + push Step A su `feat/sync-cifrato`** (richiede `AUTORIZZO` esplicito sull'elenco file modificati/nuovi sopra).
2. **Step B Sync Cifrato (solo dopo anteprima + `AUTORIZZO`):**
   - collegare `settings_routes.py`, wizard `1→2→3` (Recovery Key vs Passphrase + verifica `key_check` + spunta disattivata di default), mini-cruscotto UI 5 stati e avviso chiaro su `force_on_conflict` (*sovrascrive documenti locali col remoto, backup automatico*);
   - script di migrazione una-tantum con **`--dry-run` di default** verso `SyncApps\ArchivioDocumentiPro\{DEV, PROD}`;
   - collaudo reale su `DEV` (`8766`) tra **2 PC** (`PC Casa` ↔ `PC Ufficio`).
3. **Allineamento PC Ufficio:** copiare una sola volta `docs\governance\GLOBAL_GEMINI.md` → `C:\Users\franc\.gemini\GEMINI.md` e verificare percorsi Dropbox `PRODUZIONE`/`TEST_DEV` finché il nuovo Sync non sarà attivo.
4. **Aprire `v0.1.5` (branch dedicato):** `MIG-14` (`Ferma coda`, `Togli`, chiarezza Precontrollo, barra % reale + cronometro secondi) + 2 rifiniture reali emerse da `PLICO_21_27_test_4.pdf` (pagine continuazione a `0` righe `#34/#35`, `#50/#51` e coerenza `#48`).
5. **Audit & verifiche esterne aperte:** `pip-audit` con rete su `requirements.txt` (`pillow 13.0.0 CVE-2026-137940` + verifica `cryptography`), `TC-02`/`TC-03` (antivirus `.exe`), `TC-50` (Sync 2 PC reale), Kit Emergenza `03_backup_emergenza.bat`.

---

## ❓ Decisioni aperte
1. Alla ripresa: vuoi fare subito **commit + push** di Step A su `feat/sync-cifrato` (con `AUTORIZZO`) e passare all'anteprima di **Step B**?
2. Vuoi anche spezzare `crypto.py` / `manager.py` sotto `~400` righe prima del merge, oppure tenerli così finché Step B non è collaudato?
