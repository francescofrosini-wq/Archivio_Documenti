# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-30)*
- **Branch / Commit:** `feat/sync-cifrato` / `ba50e30586063f1d19dc85ab2adb444f4540abea` *(allineato a `origin/feat/sync-cifrato`, nessuna modifica al repo)*
- **Azioni extra fuori da Git:**
  1. **Su `PC Ufficio`:** dopo `git pull`, eseguire `--verifica` (anti-downgrade) → backup `.bak` → **`AUTORIZZO`** → copiare `docs\governance\GLOBAL_GEMINI.md` (`2026-12-30.2`) in `%USERPROFILE%\.gemini\GEMINI.md` → `--verifica` (`exit 0`).
  2. Se si avvia il collaudo Sync cifrato `DEV 8766`, usare la cartella Sync `DEV` configurata sul PC.

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-31 00:27` (`CASA` — **Blocco 1 fix `COM-21` COMPLETATO in working tree locale: tutti i 4 `🔴 CRITICO` + `A-M1..A-M5`, `B-M1/M5/M6/M9/M11` chiusi e verdi; da committare dopo `AUTORIZZO`**)
- **Branch attivo:** `feat/sync-cifrato` (`HEAD=ba50e30586063f1d19dc85ab2adb444f4540abea`, **17 file fix + `DEV-11` non ancora committati**)
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Quota / Semaforo:** **`🟢 VERDE`** *(unico valore vivo, TTL `>6h` su 5h / `>24h` su sett. = `SCONOSCIUTO` — ultimo rilevato `2026-12-31 00:15`: sett. `39%` rinnovo `1g 22h`, 5h `42%` rinnovo `1h 12m` (~`01:27`), crediti invariati; consigliato nuovo screenshot quote dopo il rinnovo 5h prima di Blocco 2 + ricontrollo `COM-21`)*
- **Stato test & qualità:** **`181 passed, 1 warning`** (`23.89s`, +4 nuovi test negativi) · **`Ruff`: All checks passed!** · **`--controllo-segreti`: `exit 0`** · **`COM-21`: ancora `🔴 BLOCCATO` finché non si chiude Blocco 2 e il ricontrollo unico**. **Governance `2026-12-30.2`: `CONGELATA`.**
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Nota UI transitoria:** `#btnEncGcRun` in `frontend/js/views/sync_encrypted_panel.js` non invia ancora `confirm_delete: true` (verrà aggiornato in Blocco 2); nel frattempo l'eliminazione reale blob GC da UI è bloccata *fail-closed* (`400`) dal backend.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (XHigh)`** *(chat fresca per **Blocco 2 fix** `upload_routes`/`migrate_legacy_sync`/`scan_quality`/`security`/`settings_routes`/UI + test `C-M6` + **1 solo ricontrollo `COM-21`** sui file toccati)*

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-30` → `2026-12-31`)
- **Blocco 1 Fix `COM-21` — 17 file autorizzati (non ancora committati, `181 passed` / `Ruff` pulito / segreti `exit 0`):**
  - **`A-C1` (`crypto_vault.py`, `manager_maintenance.py`):** `rewrap_vault_key` verifica `current_vault_key` contro `key_check` prima di rigenerare; `rotate_vault_secret` usa `SYNC_OP_LOCK`, salva backup locale `sync_vault_pre_rotate_*.json` e registra `add_log`.
  - **`A-C2` (`manager_maintenance.py`):** `garbage_collect_blobs` acquisisce `SYNC_OP_LOCK`, blocca se `bool(manifest is not None) != snapshot_exists()`, e valida il manifest completo via `_validate_manifest_basics`.
  - **`A-C3` (`manager.py`):** rollback best-effort di `sync_snapshot.enc` precedente se `archive_snapshot_history`/`write_manifest` falliscono + recupero controllato deadlock (`snapshot_mismatch_recoverable` + `force_on_conflict=True`).
  - **`A-C4` (`file_archive.py`, `bundle.py`, `transport.py`, `manager*.py`):** `compute_file_sha256` in streaming 1 MiB; `MAX_SNAPSHOT_ENC_BYTES=300 MiB`, `MAX_BLOB_ENC_BYTES=100 MiB`, `_MAX_DB_BYTES=256 MiB`, limite in streaming su `copy_file_atomic`, check `enc_size == exp_size + ENC_OVERHEAD_BYTES` sui blob prima di `.read_bytes()`.
  - **`A-M1..A-M5` (`bundle.py`, `manager_helpers.py`, `manager.py`, `manager_import.py`, `manager_maintenance.py`, `state.py`, `transport.py`, `specifica_sync_cifrato.md`):** `logs`, `job_queue` e impostazioni fuori allowlist esclusi in export e preservati localmente in import; rollback file live su errore a metà ciclo + `try/except` completi; blocco NTFS ADS `:`, char Win32, `CON .pdf`, anti-symlink/junction su `blobs/`/`history/`/`cleanup_stale_tmp`; verifica SHA su buffer letto e ricontrollo `read_manifest()` pre-publish; spec allineata (`kdf_context`, `wrap_key`, `r######_<id>.enc`, `kind="snapshot"`).
  - **`B-M1`, `B-M5`, `B-M6`, `B-M9`, `B-M11` (`sync_schemas.py`, `sync_session.py`, `sync_routes.py`, `secrets_dpapi.py`):** `remember_local: bool = False` su tutti i 4 payload; `confirm_delete: bool = False` + `min_age_seconds >= 3600` su `/gc` (`dry_run=False`); `_CACHE_EPOCH` + serializzazione `_UNLOCK_LOCK` in auto-unlock, `/init`, `/link`, `/unlock`, `/rotate`; prefisso `dpapi:` strict su Windows anche in `get_effective_api_key()`.
  - **Test (`test_sync_crypto.py`, `test_sync_transport_state.py`, `test_sync_api.py`):** 4 nuovi test di regressione/negativi (totale `181 passed`).
- **Audit `COM-21` reale precedente (`ba50e30` vs `7b314fe`):** Lotti **A=`VALIDO`** (13/13 `xhigh`, 12/12 interi), **C=`VALIDO`** (14/14 `xhigh`, 13/13 interi), **B=`INVALIDO`** (13/13 `xhigh`, 11/11 interi, refuso `L35` `StartLine 300 > EndLine 120` + `correlation_errors: 1`). Report completo in artifact `COM-21_audit_feat_sync_cifrato.md`.
- **Promemoria utente:** aggiunto `DEV-11` (*append-only* in `docs/idee_e_promemoria.md`) — comandi esterni sempre pronti in chat con `Set-Location` (da recepire in governance post-`v0.2.0`).

---

## ⏳ Da fare ora
1. **Commit checkpoint Blocco 1 (opzionale, dopo `AUTORIZZO`):** committare/pushare su `origin/feat/sync-cifrato` i 17 file verdi + `DEV-11` + `STATO_CORRENTE.md`.
2. **In chat fresca (dopo screenshot quote / rinnovo 5h ~`01:27`, `Gemini Helium (XHigh)`):** **Blocco 2 Fix** (`B-M2..M4`, `B-M7`, `B-M8`, `B-M10`, `B-M12..M15`, `C-M1..C-M5` + `confirm_delete: true` in `sync_encrypted_panel.js` + test `C-M6` residui) → **1 solo ricontrollo `COM-21`** sui file toccati (target `VALIDO` pulito su tutti i lotti!).
3. **Su `PC Ufficio`:** `git pull`, copia sicura `GLOBAL_GEMINI.md` (`2026-12-30.2`) e collaudo reale `DEV 8766` solo dopo ricontrollo `COM-21` verde.

---

## ❓ Decisioni aperte
1. Vuoi fare subito **commit + push** del Blocco 1 su `origin/feat/sync-cifrato` (nuovo `AUTORIZZO`) e poi aprire chat fresca per il Blocco 2 dopo il rinnovo 5h (~`01:27`)?
