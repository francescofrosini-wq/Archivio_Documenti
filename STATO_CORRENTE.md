# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` (`D:\Lavoro Dropbox`)
- **Branch / Commit:** `feat/sync-cifrato` @ `7b02fd0` *(aggiornamento regole Passaggio PC salvato localmente)*
- **Azioni extra fuori da Git per `PC Ufficio`:**
  1. Copiare `docs\governance\GLOBAL_GEMINI.md` in `%USERPROFILE%\.gemini\GEMINI.md` (verificare con `python dev/check_ambiente.py --verifica`).
  2. Se si avvia il collaudo Sync cifrato `DEV 8766`, usare la cartella `Z:\Lavoro Dropbox\SyncApps\ArchivioDocumentiPro\DEV`.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-30 (PC Casa — **riordino `docs/` nei 4 cassetti + `CRUSCOTTO_GLOBALE.md` completati in locale, da committare/pushare**)
- **Regola terminologia PC:** interpretare **solo `PC Ufficio` e `PC Casa`**; per ogni salvataggio usare sempre **`AUTORIZZO`** esplicito sull'anteprima puntuale dei file.
- **Branch attivo:** `feat/sync-cifrato` *(integra Sync cifrato + documenti/note PC Ufficio `eb1c906` + governance `COM-21` / `4 Cassetti` + protezioni risorse)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Stato test & qualità:** **`129 passed`** (`125` suite base/Sync + `4` nuovi in `tests/test_resource_limits.py`) · `Ruff`: **All checks passed** · `dev/verifica_moduli.py`: **`0 errori, 0 avvisi`** (`--dry-run` di default) · **`C:\Users\franc\.gemini\GEMINI.md` su PC Casa allineato** (`SHA-256: 2d49f6e29364...`) · **`pip-audit`: `pillow 13.0.0` → `CVE-2026-137940` (`NON_SFRUTTABILE` oggi; fix in `Pillow >= 13.1.0`)**.
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per la prossima sessione:**
  - **`Gemini Helium (High)`** per collaudo reale Sync cifrato su **PC Ufficio** (`Collega PC esistente` → `Ricevi aggiornamenti` → `CONFLITTO REALE` → cambio chiave) e successivo **Doppio Controllo (`COM-21`)** sull'intero ramo prima del merge finale.
  - **`Gemini Helium (Medium)`** per riorganizzazione cartelle `docs/` (`business/`, `ricerche/`, `specifiche/`, `collaudi/`) o apertura `fix/v0.1.5` (`MIG-14`).

---

## ✅ Chiuso / Diagnosi fatta (2026-12-30 — PC Casa)
- **Passo 1 — Merge `origin/fix/v0.1.4` (`eb1c906`) → `feat/sync-cifrato` (`199f142`):** uniti `COM-37`, `COM-38`, `MIG-17`, `MIG-18`, nota carico magazzino `MOD-05`, `flusso_rilascio_e_sessioni.md`, `mappa_moduli.md` e fix `except OSError` in `dev/check_ambiente.py`.
- **Passo 2 — Governance `COM-21` & `4 Cassetti`:** aggiornati `docs/governance/flusso_rilascio_e_sessioni.md` (7 controlli con semaforo `🔴/🟡/🟢`, struttura 4 cassetti, controllo silenzioso) e `docs/governance/GLOBAL_GEMINI.md`; riallineato anche `C:\Users\franc\.gemini\GEMINI.md` su **PC Casa** (con backup `.bak`).
- **Riordino `docs/` (4 cassetti) & `CRUSCOTTO_GLOBALE.md`:** spostati i 6 documenti in `docs/business/`, `docs/ricerche/`, `docs/specifiche/`, `docs/collaudi/`; creato `CRUSCOTTO_GLOBALE.md`; aggiornati `GEMINI.md`, `dev/cruscotto_note.py` (+ `cruscotto_note.html`), `dev/officina.py`/`.html`, `docs/obiettivi_progetto.json`, `docs/procedura_casa_ufficio.md`, `docs/specifiche/specifica_v0.1.2.md`. Test: `129 passed`.
- **Passo 3 — Protezioni tecniche & chiusura mappa moduli:**
  - `backend/api/upload_routes.py`: lettura a blocchi `_read_upload_limited` con tetto `MAX_PDF_MB` su tutte e 3 le rotte upload.
  - `backend/pipeline/scan_quality.py`: tetto `_MAX_SAFE_IMAGE_PIXELS = 40_000_000` + gestione `Image.DecompressionBombError`.
  - `backend/server.py`: `_open_browser_when_ready()` usa `get_port()` da `config.py`.
  - `backend/storage/sync/bundle.py`: decompressione limitata a blocchi `_read_zip_member_limited`.
  - `dev/verifica_moduli.py`: `--dry-run` di default, scrittura solo con `--write`.
  - `dev/moduli_manifest.json` + `docs/mappa_moduli.md`: mappati tutti i 21 file Sync/migrazioni/UI (`cryptography` aggiunta a `core-sync`) → **`0 errori, 0 avvisi`**.
  - `tests/test_resource_limits.py`: 4 nuovi test verdi (`129 passed` totali).

---

## ⏳ Da fare ora
1. **Su PC Ufficio:** `git checkout feat/sync-cifrato` + `git pull`, copiare `docs\governance\GLOBAL_GEMINI.md` in `%USERPROFILE%\.gemini\GEMINI.md` (`check_ambiente.py --verifica`), poi collaudo reale `DEV 8766` (`Collega PC esistente` → `Ricevi aggiornamenti` → `🟢 ALLINEATO` → `CONFLITTO REALE` → `🔁 Cambia chiave`).
2. **Riordino fisico cartelle `docs/` (4 cassetti):** `docs/business/`, `docs/ricerche/`, `docs/specifiche/`, `docs/collaudi/` + `CRUSCOTTO_GLOBALE`.
3. **Allineamenti futuri:** `fix/v0.1.5` (`MIG-14` + rifiniture `PLICO_21_27_test_4.pdf`), aggiornamento `Pillow >= 13.1.0`, verifica `TC-02`/`TC-03` e `TC-50`, revisione checkbox DPAPI preselezionate su PC condivisi.

---

## ❓ Decisioni aperte
1. Dopo il collaudo sul **2° PC (`PC Ufficio`)** e il passaggio `COM-21`: merge finale di `feat/sync-cifrato` verso la linea principale, oppure aprire prima la migrazione controllata su `PROD`?
2. Confermare se lasciare deselezionate di default le caselle *"Ricorda chiave in DPAPI locale"* su PC condivisi.
