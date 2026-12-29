# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-29 (PC Casa — **Step B2 + fix collaudo reale su `DEV 8766` completati e pushati su `origin/feat/sync-cifrato`**)
- **Stato operativo:** **Step A (`23dc7fb`) + Step B1 (`a8d74c6`) + Step B2 (`8eb4e63`) + Fix collaudo `DEV 8766` pushati** su `origin/feat/sync-cifrato` (`fix/v0.1.4` e Sync legacy intatti)
- **Branch attivo:** `feat/sync-cifrato` *(tracking `origin/feat/sync-cifrato`)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Stato test & qualità:** **`123 passed`** *(verificati `check_frontend_js.py`, `Ruff`, `pytest`)* · **Collaudo reale PC Casa OK:** `D:\Lavoro Dropbox\SyncApps\ArchivioDocumentiPro\DEV` creato con Recovery Key 256-bit, verificato e sincronizzato · **⚠️ `pip-audit`:** non eseguibile senza rete in sandbox (`pillow 13.0.0` → `CVE-2026-137940` resta nota e aperta)
- **Server DEV (`8766`):** **spento** al termine della sessione. DB `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV` è ora collegato anche al nuovo vault cifrato `DEV` su Dropbox (`D:\Lavoro Dropbox\SyncApps\ArchivioDocumentiPro\DEV`). `PROD` (`8765`) e Sync legacy restano intatti.
- **Modello consigliato per la prossima chat:**
  - **`Gemini Helium (High)`** per collaudo reale su **PC Ufficio** (`Collega PC esistente` → `Ricevi aggiornamenti` → `CONFLITTO REALE` → cambio chiave `Recovery Key ↔ Passphrase`) e successivo split dei 5 moduli lunghi prima del merge finale.
  - **`Gemini Helium (Medium)`** se vuoi aprire `fix/v0.1.5` (`MIG-14` + rifiniture plichi).

---

## ✅ Chiuso / Diagnosi fatta (2026-12-29)
- **Collaudo reale PC Casa (`DEV 8766` + Dropbox) & Fix UX/UI (committato e pushato su `origin/feat/sync-cifrato`):**
  - `backend/api/sync_routes.py`: aggiunta rotta `POST /api/sync-enc/pick-folder` protetta da `verify_local_mutation` e `_PICK_FOLDER_LOCK` (micro-processo `tkinter.filedialog.askdirectory` isolato e sicuro per Uvicorn).
  - `frontend/js/views/settings_view.js`: lucchetto sezione 4 reso inequivocabile (`🔒 Protetto` + `Sblocca modifiche` ↔ `🔓 Modifiche attive` + `Blocca e proteggi`) ed esteso alla configurazione di **`4b.`** lasciando sempre liberi `Invia`/`Ricevi`/`Backup`/`Verifica ora`/`Blocca RAM`/`Sblocca vault`.
  - `frontend/js/views/sync_encrypted_panel.js`: pulsante **`📁 Sfoglia...`**, bozza persistente `pendingFolderDraft` (non sparisce più dopo `Verifica ora` o toggle lucchetto), *Poka-Yoke* su `Salva cartella` a campo vuoto e protezione controlli sensibili con lucchetto.
  - `tests/test_sync_api.py`: aggiunto `test_pick_folder_returns_path_and_handles_cancel`.
  - `docs/idee_e_promemoria.md`: registrata **`MIG-15`** (riprogettazione organica `/impostazioni` + sezione `4b.`, distinzione selettori *"Primo PC / Secondo PC"* dal CTA *"Crea vault cifrato"*, e **tour guidato passo-passo con cursore/indicatore visivo** collegato a `COM-14`).
  - **Nota Chrome:** la fascia rossa *"Warning: This page is not loaded over HTTPS"* vista su `127.0.0.1:8766` **non è della nostra app** (iniettata da un'estensione di Chrome su pagine `http://`; `0` errori console, `71/71` risorse OK).
- **Step B2 (`8eb4e63`), Step B1 (`a8d74c6`) e Step A (`23dc7fb`) già committati e pushati su `origin/feat/sync-cifrato`.**
- **Debito tecnico noto (rinviato a dopo collaudo 2 PC, prima del merge finale):** `manager.py` (`829`), `sync_routes.py` (`809`), `crypto.py` (`600`), `state.py` (`531`), `sync_encrypted_panel.js` (~`740` righe) superano il target `~350–400` righe.

---

## ⏳ Da fare ora
1. **Collaudo reale sul 2° PC (`PC Ufficio` — `DEV 8766`):**
   - `git pull` su `feat/sync-cifrato`, avviare `dev\avvia_dev.bat` (dopo aver salvato/chiuso eventuali prove legacy);
   - sezione `4b.` → `Sblocca modifiche` → **`📁 Sfoglia...`** → stessa cartella Dropbox `SyncApps\ArchivioDocumentiPro\DEV` → **`Salva cartella`**;
   - **`Collega PC esistente`** con la Recovery Key salvata → **`Ricevi aggiornamenti`** → verifica **`🟢 ALLINEATO`**, test **`CONFLITTO REALE`**, test **`🔁 Cambia chiave`**.
2. **Split moduli lunghi** (`manager.py`, `sync_routes.py`, `crypto.py`, `state.py`, `sync_encrypted_panel.js`) prima del merge finale (già concordato).
3. **Micro-rifiniture rimandate in `dev/migrate_legacy_sync.py` / UI:** rimozione `sync_vault.json` orfano su export fallito, ristampa `missing_files` post-export, messaggio dedicato se `--target` è un file, reset `wizardMode` su cambio cartella, bozza `MIG-15`.
4. **Allineamento PC Ufficio / `v0.1.5` / Audit esterni:** copia `GLOBAL_GEMINI.md`, `MIG-14` + rifiniture `PLICO_21_27_test_4.pdf`, `pip-audit` con rete (`pillow 13.0.0 CVE-2026-137940` + `cryptography`), `TC-02`/`TC-03`, `TC-50`, Kit Emergenza `03_backup_emergenza.bat`.

---

## ❓ Decisioni aperte
1. Dopo il collaudo sul **2° PC (`PC Ufficio`)**: procedere con lo **split dei 5 moduli lunghi** e merge verso la linea principale, oppure aprire prima la migrazione controllata su `PROD`?
2. Pianificare la revisione UX **`MIG-15`** (`/impostazioni`, card `4b.` e tour guidato con cursore `COM-14`) in `v0.2.0` / pre-Beta.
