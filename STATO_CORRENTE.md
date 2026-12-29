# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-29 (PC Casa — **Step B2 committato e pushato su `origin/feat/sync-cifrato`**)
- **Stato operativo:** **Step A (`23dc7fb`) + Step B1 (`a8d74c6`) + Step B2 pushati su `origin/feat/sync-cifrato`** · `fix/v0.1.4` (`7b314fe`) e Sync legacy intatti
- **Branch attivo:** `feat/sync-cifrato` *(tracking `origin/feat/sync-cifrato`)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Stato test & qualità:** **`122 passed in 19.85s`** *(1 `UserWarning` intenzionale del test ZIP duplicato)* · **`Frontend JS: 16/16 OK`** · **`Ruff: All checks passed!`** · **⚠️ `pip-audit`:** non eseguibile senza rete in sandbox (`pillow 13.0.0` → `CVE-2026-137940` resta nota e aperta)
- **Server DEV (`8766`):** **spento**. DB `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV` e reale `ArchivioDocumentiPro` restano allineati agli export legacy su Dropbox (`DB_CONDIVISO_ARCHIVIO_DOCUMENTI\{PRODUZIONE, TEST_DEV}`).
- **Modello consigliato per il prossimo blocco:**
  - **`Gemini Helium (High)`** per commit/push Step B2 (su `AUTORIZZO`), collaudo reale UI/2 PC su `DEV 8766` e successivo split dei moduli lunghi prima del merge finale.
  - **`Gemini Helium (Medium)`** se vuoi aprire `fix/v0.1.5` (`MIG-14` + rifiniture plichi).

---

## ✅ Chiuso / Diagnosi fatta (2026-12-29)
- **Step B2 UI, badge 5 stati, migrazione `--dry-run` e test (committato e pushato su `origin/feat/sync-cifrato`):**
  - `frontend/js/views/sync_encrypted_panel.js`: pannello autonomo `4b. Sync 2 PC Cifrato (Zero-Knowledge)` con wizard `1→2→3` (Recovery Key 256-bit offline + scheda `.html` solo locale, oppure Passphrase ≥20 caratteri `Argon2id`), verifica conferma + spunta `acknowledge_loss` disattivata di default, `remember_local` DPAPI, `Invia modifiche`/`Ricevi aggiornamenti`, blocco/sblocco RAM, rotazione chiave senza ricifrare blob (con avviso se `dpapi_saved=False`), storico `history/` con rollback confermato, GC prima in `dry_run: true`. Piena conformità a `test_frontend_form_a11y.py`.
  - `frontend/js/views/settings_view.js`: montato il pannello cifrato sotto la sezione 4 lasciando intatti Azienda, Sync legacy e Backup.
  - `frontend/js/app.js`: `#syncStatusDot` e `#syncAlertBar` mostrano i 5 stati del Sync cifrato quando configurato (fallback legacy altrimenti) + avviso `beforeunload` su `DA_INVIARE`.
  - `backend/api/sync_routes.py`: micro-rifinitura `(secret_val or confirm_val)` e `(new_secret or confirm_val)` su `/init` e `/rotate` per bloccare conferme orfane.
  - `dev/migrate_legacy_sync.py`: migrazione una-tantum con **`--dry-run` di default** (`--write` esplicito), sola lettura sulla sorgente legacy, staging isolato senza toccare il DB live, guardie anti-sovrapposizione e `PROD`↔`DEV`, passphrase solo via `getpass`.
  - `tests/test_sync_api.py` (test `test_manual_recovery_confirm_only_rejected`) e **nuovo** `tests/test_migrate_legacy_sync.py` (4 test su dry-run, guardie, checksum corrotto, write cifrato e blocco doppio write).
  - **Audit *Avvocato del Diavolo* B2 (2 giri) applicato e chiuso (`122 passed`):**
    - Giro 1: `try/except` DPAPI su `/init` e `/link` (`dpapi_saved=False` + `warning` + `recovery_key` preservata); blocco separato `🔒 Blocca RAM` + `🧹 Dimentica chiave locale`; `resetPanelTransientState()` su cambio cartella/lock; verifica reinserimento obbligatoria Recovery Key + guardia `beforeunload`; fallback `st.env || "N/D"`; pulizia campi password al cambio KDF; `missing_archive_refs` e blocco residui cifrati in `migrate_legacy_sync.py`.
    - Giro 2: flag `_MANUAL_LOCKED` su `POST /api/sync-enc/lock` (evita l'auto-sblocco immediato da DPAPI); `try/except` DPAPI anche su `/unlock`; azzeramento `lastGcPreview` dopo `dry_run: false`, `export` e `history/restore` (disabilita subito il tasto rosso GC); `withBusy` su `btnEncToggleMaint` + `Invio` su verifica Recovery Key; blocco `-wal`/`-journal` residui in sorgente legacy e blocco `--write` su qualsiasi `target_dir` non vuota in `migrate_legacy_sync.py`.
  - **Debito tecnico noto (rinviato a dopo collaudo UI, prima del merge finale):** `manager.py` (`829`), `sync_routes.py` (`758`), `crypto.py` (`600`), `state.py` (`531`), `sync_encrypted_panel.js` (~`667` righe) superano il target `~350–400` righe.
- **Step A (`23dc7fb`) e Step B1 (`a8d74c6`) già committati e pushati su `origin/feat/sync-cifrato`.**
- **Sessione precedente già chiusa su `fix/v0.1.4` (`7b314fe`).**

---

## ⏳ Da fare ora
1. **Collaudo reale su `DEV` (`8766`):** aprire `http://127.0.0.1:8766/impostazioni`, provare wizard `1→2→3`, `Invia`/`Ricevi`, `🔒 Blocca RAM`, cambio chiave `Recovery Key ↔ Passphrase`, `CONFLITTO REALE` e prova `--dry-run` di `dev/migrate_legacy_sync.py` su `TEST_DEV` → `SyncApps\ArchivioDocumentiPro\DEV` tra **2 PC** (`PC Casa` ↔ `PC Ufficio`).
2. **Split moduli lunghi** (`manager.py`, `sync_routes.py`, `crypto.py`, `state.py`, `sync_encrypted_panel.js`) prima del merge finale (già concordato).
3. **Micro-rifiniture rimandate in `dev/migrate_legacy_sync.py` / UI:** rimozione `sync_vault.json` orfano su export fallito, ristampa `missing_files` post-export, messaggio dedicato se `--target` è un file, reset `wizardMode` su cambio cartella.
4. **Allineamento PC Ufficio / `v0.1.5` / Audit esterni:** copia `GLOBAL_GEMINI.md`, `MIG-14` + rifiniture `PLICO_21_27_test_4.pdf`, `pip-audit` con rete (`pillow 13.0.0 CVE-2026-137940` + `cryptography`), `TC-02`/`TC-03`, `TC-50`, Kit Emergenza `03_backup_emergenza.bat`.

---

## ❓ Decisioni aperte
1. Avviare il **collaudo reale UI su `DEV 8766`** (ed eventualmente una prova **`--dry-run`** di `dev/migrate_legacy_sync.py` sulla cartella `TEST_DEV` di Dropbox)?
2. Vuoi fare lo **split dei 5 moduli lunghi** subito dopo il collaudo su `DEV 8766` (prima del merge finale)?
