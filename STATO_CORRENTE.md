# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-31)*
- **Branch / Commit:** `feat/sync-cifrato` / `5012bdacc0a21ed5df75c14c8095919f45f8e71c` *(allineato a `origin/feat/sync-cifrato`; **27 file Blocco 2 modificati localmente, non ancora committati**)*
- **Azioni extra fuori Git:**
  1. **Su `PC Ufficio`:** dopo `git pull`, eseguire `--verifica` (anti-downgrade) → backup `.bak` → **`AUTORIZZO`** → copiare `docs\governance\GLOBAL_GEMINI.md` (`2026-12-30.2`) in `%USERPROFILE%\.gemini\GEMINI.md` → `--verifica` (`exit 0`).
  2. Se si avvia il collaudo Sync cifrato `DEV 8766`, usare la cartella Sync `DEV` configurata sul PC.

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-31 00:39` (`CASA` — **Blocco 1 + Blocco 2 fix `COM-21` completati e verdi in locale; pronto per commit checkpoint e 1 solo ricontrollo formale `COM-21`**)
- **Branch attivo:** `feat/sync-cifrato` (`HEAD=5012bdacc0a21ed5df75c14c8095919f45f8e71c`, **27 file Blocco 2 non ancora committati**)
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Quota / Semaforo:** **`🟢 VERDE`** *(unico valore vivo, TTL `>6h` su 5h / `>24h` su sett. = `SCONOSCIUTO` — ultimo rilevato `2026-12-31 00:15`: sett. `39%` rinnovo `1g 22h`, 5h `42%` rinnovo ~`01:27`, crediti invariati; inviare **nuovo screenshot quote** prima del ricontrollo `COM-21`)*
- **Stato test & qualità:** **`187 passed, 1 warning`** (`31.24s`, +6 nuovi test `C-M6`/regressione) · **`Ruff`: All checks passed!** · **`check_frontend_js.py`: 17/17 OK** · **`--controllo-segreti`: `exit 0`** · **`COM-21`: ancora `🔴 BLOCCATO` finché non si chiude l'unico ricontrollo formale**. **Governance `2026-12-30.2`: `CONGELATA`.**
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (XHigh)`** *(già attivo — necessario per il ricontrollo `COM-21` critico)*

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-30` → `2026-12-31`)
- **Blocco 1 Fix `COM-21` (commit `5012bda`, pushato su `origin/feat/sync-cifrato`):** tutti i 4 `🔴 CRITICO` (`A-C1..A-C4`), `A-M1..A-M5`, `B-M1`, `B-M5`, `B-M6`, `B-M9`, `B-M11` + `DEV-11` (`181 passed`).
- **Blocco 2 Fix `COM-21` (27 file locali, non ancora committati, `187 passed` / `Ruff` pulito / `JS 17/17` / segreti `exit 0`):**
  - **`B-M10` (`config.py`, `local_screening.py`, `upload_routes.py`):** aggiunti limiti `MAX_BATCH_FILES=50`, `MAX_BATCH_TOTAL_MB=150`, `MAX_PDF_PAGES=200`.
  - **`B-M14` (`scan_quality.py`):** normalizzazione `RGBA`/`LA`/`PA` su sfondo bianco e `I;16`/`I`/`F` affine su `0..255` (nota minore: un'immagine `F` completamente piatta `0.5` mappa a `0.0` ma resta `SCARSA`, non `BIANCA`).
  - **`B-M2`, `B-M3`, `B-M4`, `B-M15` (`upload_routes.py`):** fasi sincrone spostate in `asyncio.to_thread`; lock esclusivo/`409` sui percorsi `sync_mode` + `clear_queue_stop()`; flag `_WORKER_RERUN_REQUESTED` anti *lost-wakeup*; `batch_id` passato a `get_queue_counts()`.
  - **`B-M8` (`security.py`, `server.py` + 10 test `TestClient`):** verifica stretta della porta su `Origin` e middleware `Host` su tutte le rotte (inclusa `GET /` con token locale); zero eccezioni `testserver` in produzione.
  - **`B-M7`, `B-M12`, `B-M13` (`sync_session.py`, `sync_routes.py`, `settings_routes.py`):** helper unico `_validate_sync_folder_path` (assolutezza, no file/root/dir sistema/overlap bidirezionale/incroci `PROD`/`DEV`); `add-alias` rimuove solo i motivi di intestatario; `/api/db/reset` richiede `confirm=True` e chiama `_clear_vault_cache()` se `include_settings=True`.
  - **`C-M1`, `C-M2`, `C-M3` (`dev/migrate_legacy_sync.py`):** cleanup completo multi-artefatto su `Exception`/`KeyboardInterrupt`; blocco symlink/junction; ricontrollo SHA-256 + sidecar `-wal`/`-journal` dopo la copia in staging (anti-TOCTOU).
  - **UI (`sync_encrypted_panel.js`, `settings_view.js`):** `#btnEncGcRun` invia `confirm_delete: true` (risolta la nota transitoria); `C-M4` (`reloadPanel` non nasconde errori di rete dietro stato stantio); `C-M5` (`#btnClearLogs` protetto da `critDis`, `withBusy`, `showConfirm`); `/api/db/reset` invia `confirm: true`.
  - **Test (`C-M6` + `B-M3/M7/M8/M10/M12/M13/M14/M15` + `C-M1/M2/M3`):** nuovi test in `test_sync_api.py`, `test_migrate_legacy_sync.py`, `test_queue_stop_and_progress.py`, `test_resource_limits.py`, `test_sync_transport_state.py` + `base_url="http://127.0.0.1:8765"` nei 10 test storici.
- **Audit `COM-21` reale precedente (`ba50e30`):** report in `C:\Users\franc\.gemini\antigravity\brain\475fc021-cbc0-4bb8-96cb-b1866114fcb8\COM-21_audit_feat_sync_cifrato.md` (Lotti A=`VALIDO`, C=`VALIDO`, B=`INVALIDO` per nota `L35`+`correlation_errors: 1`).

---

## ⏳ Da fare ora
1. **Commit + push checkpoint Blocco 2** su `origin/feat/sync-cifrato` (dopo `AUTORIZZO`).
2. **Screenshot quote fresco (`DEV-10` — rinnovo 5h ~`01:27`) → 1 solo ricontrollo formale `COM-21`** sui soli file toccati rispetto a `ba50e30` (Lotti A, B, C con `Gemini Helium (XHigh)`, target **`VALIDO`** pulito su tutti i lotti via `verifica_audit_subagent.py`).
3. **Su `PC Ufficio`:** `git pull`, copia sicura `GLOBAL_GEMINI.md` (`2026-12-30.2`) e collaudo reale `DEV 8766` solo dopo ricontrollo `COM-21` verde.

---

## ❓ Decisioni aperte
1. Vuoi che esegua subito **commit + push** del Blocco 2 su `origin/feat/sync-cifrato` (con `AUTORIZZO`)?
2. Per l'unico ricontrollo `COM-21`, preferisci mandarmi ora uno screenshot quote fresco e avviarlo subito oppure attendere il rinnovo 5h (~`01:27`)?
