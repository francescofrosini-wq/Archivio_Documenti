# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-30)*
- **Branch / Commit:** `feat/sync-cifrato` *(governance `2026-12-30.2` consolidata e pushata su `origin/feat/sync-cifrato` — vedi `git log -1` per hash)*
- **Azioni extra fuori da Git:**
  1. **Su `CASA`:** ✅ allineato a `2026-12-30.2` (backup `GEMINI.md.bak.20261230_2`, `SHA-256 LF: 3a33cab98df1...`, `check_ambiente.py --verifica` → `exit 0`).
  2. **Su `PC Ufficio`:** dopo `git pull`, eseguire `--verifica` (anti-downgrade) → backup `.bak` → **`AUTORIZZO`** → copiare `docs\governance\GLOBAL_GEMINI.md` (`2026-12-30.2`) in `%USERPROFILE%\.gemini\GEMINI.md` → `--verifica` (`exit 0`).
  3. Se si avvia il collaudo Sync cifrato `DEV 8766`, usare la cartella Sync `DEV` configurata sul PC.

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-30 23:17` (`CASA` — blindatura governance `2026-12-30.2` completata, **`BLOCCO 1–4`** chiusi, pronto per commit/push su `feat/sync-cifrato`)
- **Branch attivo:** `feat/sync-cifrato`
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Quota / Semaforo:** **`🟢 VERDE`** *(aggiornato `2026-12-30 23:10`: sett. `45%` rinnovo `1g 23h`, 5h `64%` rinnovo `2h 17m`; riserva Claude/GPT invariata)*
- **Stato test & qualità:** **`168 passed, 1 warning`** · `Ruff`: **All checks passed** · `--controllo-segreti`: **`exit 0`** · `check_ambiente.py --verifica`: **`exit 0` (`v2026-12-30.2`, `SHA-256 LF: 3a33cab98df1...`)** · `dev/requirements-dev.lock.txt`: `pytest==9.2.0` · `pip-audit`: `pillow 13.0.0` → `CVE-2026-137940` (`NON_SFRUTTABILE`; `13.1.0` non ancora su PyPI)
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (XHigh)`** *(ricontrollo `COM-21` finale dei fix governance + vero `COM-21` a lotti su `feat/sync-cifrato`)*

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-30`)
- **Audit `AUDIT-GOV-1` (`967e0801`) + `AUDIT-GOV-2` (`755f499c`) + `RECHECK-GOV` (`7841f24c`) + verifica `BLOCCO 3` (`a5d34cd0`):** verdetto **`PASSA CON RISERVE`** (`0 🔴 CRITICO`, `16/16` chiusi), poi chiuse in **`BLOCCO 4`** anche le 3 rifiniture `🟡 MEDIO` (`YOUR_...:` vincolo password, `.stat()` diretto su `PermissionError`, test non-placebo/`os.stat`/`Requirement=None`).
- **`BLOCCO 1` (tecnico):** `.gitattributes`, `pytest>=8.0.0` in `dev/requirements-dev.txt` + lockfile (`35` pacchetti), `dev/check_ambiente.py` (LF/CRLF + BOM, fail-closed manifest/ref, anti-downgrade, PEP 503/508, anti-segreti UTF-16LE/URL/estensioni, scrittura atomica, allowlist `winget`), `dev/inizia_sessione.bat` e `dev/chiudi_sessione.bat` (exit code bloccanti `15`/segreti `30` + `--verifica` + `BACKOFFICE_CRUSCOTTO` parametrizzato), `dev/verifica_audit_subagent.py` (correlazione `call_id`, JSON malformati, figli/nipoti/`PermissionError`, `--git-diff-base` working-tree/untracked/`quotepath`, `end < start`, conflitti modello), 3 suite test verdi.
- **`BLOCCO 2` (governance `2026-12-30.2`):** chiusi bypass `Model:` oltre `inherit`, deroghe auto-scritte in `STATO_CORRENTE.md`, `Promemoria:` *append-only* anti-injection, separazione `x.Y.0` vs `ACCETTO AUDIT RIDOTTO`, uniformità `SALTA QUOTE`/link/`sviluppo-v0`/`CRUSCOTTO_GLOBALE.md`/`coda_ricerche.md`.

---

## ⏳ Da fare ora
1. **In chat fresca (`Gemini Helium (XHigh)`):** eseguire **`COM-21` vero su `feat/sync-cifrato` a lotti** *(A: Crypto/Transport/State, B: API/Upload/DPAPI, C: UI/Script/Test)*.
2. **Su `PC Ufficio`:** `git pull`, sequenza sicura copia `GLOBAL_GEMINI.md` (`2026-12-30.2`) e collaudo reale `DEV 8766`.
3. **Allineamenti futuri:** rifiniture `PLICO_21_27_test_4.pdf`, `Pillow >= 13.1.0`, verifica `TC-02`/`TC-03` e `TC-50`.

---

## ❓ Decisioni aperte
1. Dopo collaudo `PC Ufficio` e `COM-21` sul codice Sync cifrato: merge di `feat/sync-cifrato` verso la linea principale o prima migrazione controllata su `PROD`?
