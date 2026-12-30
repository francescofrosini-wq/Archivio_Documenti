# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-30 (PC Casa — **split moduli lunghi + micro-rifiniture Sync completati e pushati su `origin/feat/sync-cifrato`**)
- **Stato operativo:** `origin/feat/sync-cifrato` allineato a **`3118111`** (`fix/v0.1.4` e Sync legacy intatti)
- **Branch attivo:** `feat/sync-cifrato` *(tracking `origin/feat/sync-cifrato`, **albero pulito**)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Stato test & qualità:** **`123 passed, 1 warning`** verificati dopo lo split + **`8 passed`** su `tests/test_migrate_legacy_sync.py` dopo le micro-rifiniture (`check_frontend_js.py` `17/17 OK`, `Ruff` pulito, import-order `IMPORTS_OK`) · **Collaudo reale PC Casa OK** su `D:\Lavoro Dropbox\SyncApps\ArchivioDocumentiPro\DEV` · **⚠️ `pip-audit`:** da eseguire con rete (`pillow 13.0.0` → `CVE-2026-137940` aperta)
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per la prossima chat:**
  - **`Gemini Helium (High)`** per collaudo reale su **PC Ufficio** (`Collega PC esistente` → `Ricevi aggiornamenti` → `CONFLITTO REALE` → cambio chiave) e successivo **Doppio Controllo *Avvocato del Diavolo* (`COM-21`)** sull'intero ramo `feat/sync-cifrato` prima del merge finale.
  - **`Gemini Helium (Medium)`** se vuoi aprire `fix/v0.1.5` (`MIG-14` + rifiniture plichi) o bozza `MIG-15`.

---

## ✅ Chiuso / Diagnosi fatta (2026-12-30)
- **Push su `origin/feat/sync-cifrato` (`152c67a..3118111`):**
  - `247c51d` — `docs: registra MIG-16 (radar autofatture estere TD17/18/19, VIES, Danea)`
  - `82ef05e` — **Split dei 5 moduli lunghi in 13 file** (zero cambi funzionali, zero modifiche a `tests/`, `dev/`, `server.py`, `settings_routes.py`, `settings_view.js`, `app.js`):
    - `crypto.py` (`424`) + `crypto_vault.py` (`214`)
    - `state.py` (`209`) + `state_hash.py` (`332`)
    - `manager.py` (`338`) + `manager_helpers.py` (`111`) + `manager_maintenance.py` (`266`) + `manager_import.py` (`237`)
    - `sync_routes.py` (`437`) + `sync_schemas.py` (`68`) + `sync_session.py` (`271`)
    - `sync_encrypted_panel.js` (`462`) + `sync_encrypted_templates.js` (`275`, cross-check `8/8` funzioni OK)
  - `3118111` — **Micro-rifiniture Sync:**
    - `dev/migrate_legacy_sync.py`: messaggio dedicato se `--target` è un file; rimozione automatica `sync_vault.json` orfano su export fallito; `export_missing_files` ristampato post-export.
    - `frontend/js/views/sync_encrypted_panel.js`: `resetWizard = true` in `resetPanelTransientState` (cambio cartella, init, link).
    - `tests/test_migrate_legacy_sync.py`: aggiunti 2 test mirati (`8 passed`).
- **Ambiente PC Casa:** `dev/check_ambiente.py --verifica` tutto **[OK]** (Python `3.14.11`, Git `2.56.1`, Node `26.15.1`, VS Code `1.151.1`, Dropbox `283.4.6250`, Chrome `159.0.8154.113`).

---

## ⏳ Da fare ora
1. **Collaudo reale sul 2° PC (`PC Ufficio` — `DEV 8766`):**
   - `git checkout feat/sync-cifrato` && `git pull` (`caff59c` o successivo), `python dev/check_ambiente.py --verifica`, avviare `dev\avvia_dev.bat`;
   - sezione `4b.` → `Sblocca modifiche` → **`📁 Sfoglia...`** → cartella Dropbox `SyncApps\ArchivioDocumentiPro\DEV` → **`Salva cartella`**;
   - **`Collega PC esistente`** con Recovery Key salvata → **`Ricevi aggiornamenti`** → verifica **`🟢 ALLINEATO`**, test **`CONFLITTO REALE`**, test **`🔁 Cambia chiave`**.
2. **Tailscale (opzionale / predisposizione futura `LAN_SERVER`):** installare su `PC Casa` (`pc-casa`) e `PC Ufficio` (`pc-ufficio`) con lo stesso account, lasciare `Exit Node` spento e verificare `tailscale status` / `tailscale ping`. *(Nota: oggi l'app ascolta solo su `127.0.0.1` — `8765` PROD / `8766` DEV — quindi non viene esposta in rete via Tailscale).*
3. **Audit *Avvocato del Diavolo* (`COM-21`)** sull'intero ramo `feat/sync-cifrato` (in contesto fresco) **dopo** il collaudo sul 2° PC e **prima** del merge finale.
4. **Allineamento PC Ufficio / `v0.1.5` / Audit esterni:** copia `docs\governance\GLOBAL_GEMINI.md` in `%USERPROFILE%\.gemini\GEMINI.md`, `MIG-14` + rifiniture `PLICO_21_27_test_4.pdf`, `pip-audit` con rete (`pillow 13.0.0 CVE-2026-137940` + `cryptography`), `TC-02`/`TC-03`, `TC-50`, Kit Emergenza `03_backup_emergenza.bat`.

---

## ❓ Decisioni aperte
1. Dopo il collaudo sul **2° PC (`PC Ufficio`)** e l'audit `COM-21`: merge di `feat/sync-cifrato` verso la linea principale, oppure aprire prima la migrazione controllata su `PROD`?
2. Pianificare la revisione UX **`MIG-15`** (`/impostazioni`, card `4b.` e tour guidato con cursore `COM-14`) in `v0.2.0` / pre-Beta.
