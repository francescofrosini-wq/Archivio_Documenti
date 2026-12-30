# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-30 (PC Casa — **merge `origin/fix/v0.1.4` dentro `feat/sync-cifrato` completato**)
- **Regola terminologia PC:** interpretare **solo `PC Ufficio` e `PC Casa`**; per ogni salvataggio usare sempre **`AUTORIZZO`** esplicito sull'anteprima puntuale dei file.
- **Branch attivo:** `feat/sync-cifrato` *(integra Sync cifrato `8057901` + documenti/note PC Ufficio `eb1c906`)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Stato test & qualità:** `123 passed` (suite Sync/base) + `8 passed` (`test_migrate_legacy_sync.py`) · `Ruff` pulito · **`pip-audit`: `pillow 13.0.0` → `CVE-2026-137940` (`NON_SFRUTTABILE` oggi, `ImageMath` non usato; fix disponibile in `Pillow >= 13.1.0`)**.
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per il prossimo blocco:**
  - **`Gemini Helium (Medium)`** per **Passo 2**: riorganizzazione **4 Cassetti** (`docs/business/`, `docs/ricerche/`, `docs/specifiche/`, `docs/collaudi/`) + checklist **`COM-21`** (7 controlli con semaforo) in `docs/governance/flusso_rilascio_e_sessioni.md` e `GLOBAL_GEMINI.md`.
  - **`Gemini Helium (High)`** per **Passo 3** (piccole protezioni codice: limite upload `upload_routes.py`, `Image.MAX_IMAGE_PIXELS`, `get_port()` in `server.py`, `bundle.py` RAM cap, `--dry-run` in `verifica_moduli.py`) e collaudo reale Sync su **PC Ufficio**.

---

## ✅ Chiuso / Diagnosi fatta (2026-12-30)
- **Merge `origin/fix/v0.1.4` (`eb1c906`) → `feat/sync-cifrato` (PC Casa):**
  - Portati senza conflitti sul codice: `COM-37` (modalità accesso AI), `COM-38` (strategia piano finanziario & ERP), `MIG-17` (verifica fornitori/autofatture Danea), `MIG-18` (igiene campi UI/paste/tab), nota carico magazzino `MOD-05`, `flusso_rilascio_e_sessioni.md`, `mappa_moduli.md` e `dev/check_ambiente.py` (aggiunto `except OSError` su `check_global_governance()`).
  - Mantenuti `MIG-15` e `MIG-16` già presenti su `feat/sync-cifrato`.
- **Sync Cifrato Zero-Knowledge (PC Casa):** split 5 moduli lunghi (`82ef05e`), micro-rifiniture (`3118111`), collaudo reale `DEV` OK su `D:\Lavoro Dropbox\SyncApps\ArchivioDocumentiPro\DEV`.
- **Letture e diagnosi PC Ufficio (`D:\Lavoro Dropbox\SVILUPPO\DA_LEGGERE\`):** `01..06` pronti; audit sola lettura su `feat/sync-cifrato` = `0 CRITICO`, `4 MEDIO` (`server.py` porta `8765` hardcoded, `bundle.py` cap RAM ZIP, checkbox DPAPI preselezionate, `verifica_moduli.py` senza `--dry-run`).
- **Contabilità autofatture 2026 (PC Ufficio):** `194 + 18 = 212` fornitori verificati in Danea, invio `9/RC → 26/RC` eseguito (in attesa esito SdI).

---

## ⏳ Da fare ora
1. **Passo 2 — Ordine documenti (`4 Cassetti`) & Checklist 7 controlli (`COM-21`):** formalizzare in `docs/governance/flusso_rilascio_e_sessioni.md` (richiamata in `GLOBAL_GEMINI.md`) e organizzare `docs/` in `business/`, `ricerche/`, `specifiche/`, `collaudi/` + `CRUSCOTTO_GLOBALE`.
2. **Passo 3 — Piccole protezioni tecniche (4 rilievi `MEDIO` + `doc 06`):** `upload_routes.py` (limite dimensione prima di `await f.read()`), `scan_quality.py` (`MAX_IMAGE_PIXELS`), `server.py` (`get_port()`), `bundle.py` (cap decompressione ZIP), `dev/verifica_moduli.py` (`--dry-run` di default).
3. **Collaudo reale sul 2° PC (`PC Ufficio` — `DEV 8766`):** `Collega PC esistente` → `Ricevi aggiornamenti` → `🟢 ALLINEATO` → test `CONFLITTO REALE` → `🔁 Cambia chiave`.
4. **Allineamenti futuri:** `v0.1.5` (`MIG-14` + rifiniture `PLICO_21_27_test_4.pdf`), aggiornamento `Pillow >= 13.1.0`, verifica `TC-02`/`TC-03`, `TC-50`, allineamento `GLOBAL_GEMINI.md` su PC Ufficio.

---

## ❓ Decisioni aperte
1. Dopo il collaudo sul **2° PC (`PC Ufficio`)** e il passaggio `COM-21`: merge finale di `feat/sync-cifrato` verso la linea principale, oppure aprire prima la migrazione controllata su `PROD`?
2. Confermare se spuntare (o tenere deselezionate di default) le caselle *"Ricorda chiave in DPAPI locale"* su PC condivisi.
