# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-30)*
- **Branch / Commit:** `feat/sync-cifrato` / commit di chiusura Top 5 governance + fix FIFO Antigravity *(immediatamente successivo a `00607f90c4345aac3f9ca8cde04eebfdfa4a87ae`; vedi hash esatto nell'handoff in chat / `origin/feat/sync-cifrato`)*
- **Azioni extra fuori da Git:**
  1. **Su `CASA`:** `check_ambiente.py --verifica` confermato **`exit 0`** da PowerShell esterno (`GLOBAL_GEMINI.md` `2026-12-30.2`, SHA-256 LF `3a33cab98df1...`, 8/8 software `[OK]`, Inno Setup `6.7.3`).
  2. **Su `PC Ufficio`:** dopo `git pull`, eseguire `--verifica` (anti-downgrade) → backup `.bak` → **`AUTORIZZO`** → copiare `docs\governance\GLOBAL_GEMINI.md` (`2026-12-30.2`) in `%USERPROFILE%\.gemini\GEMINI.md` → `--verifica` (`exit 0`).
  3. Se si avvia il collaudo Sync cifrato `DEV 8766`, usare la cartella Sync `DEV` configurata sul PC.

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-31 00:05` (`CASA` — **Top 5 audit governance + verificatore FIFO Antigravity chiusi, committati e pushati; governance CONGELATA fino al dopo-`v0.2.0`**)
- **Branch attivo:** `feat/sync-cifrato` *(allineato a `origin/feat/sync-cifrato`)*
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB; `sync_meta` cifrato dentro `sync_snapshot.enc`)*
- **Quota / Semaforo:** **`🟢 VERDE`** *(unico valore vivo, TTL `>6h` su 5h / `>24h` su sett. = `SCONOSCIUTO` — ultimo rilevato `2026-12-30 23:10`: sett. `45%` rinnovo `1g 23h`, 5h `64%` rinnovo `2h 17m`; da rinfrescare con screenshot prima del `COM-21` se superate le `6h`)*
- **Stato test & qualità:** **`177 passed, 1 warning`** (`22.56s`) · **`Ruff`: All checks passed!** · **`--controllo-segreti`: `exit 0`** · **`--verifica` esterno: `exit 0`** (`2026-12-30.2`). **Governance `2026-12-30.2`: `CONGELATA` post-fix Top 5.**
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (XHigh)`** *(audit **`COM-21` reale su `feat/sync-cifrato` a lotti**)*

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-30` → `2026-12-31`)
- **Chiusura Top 5 Audit Governance (`GOV-01..05`, `GOV-07..10`, `GOV-14..15`) — 19 file (+ EOL working-tree):**
  - **`GOV-01` / `GOV-04` (`dev/prepara_postazione.bat`, `dev/inizia_sessione.bat`, `docs/procedura_casa_ufficio.md`):** `pytest` al posto di `unittest`, propagazione exit code, anti-stub `WindowsApps` + `py -3`, guardia `rmdir .venv`, zero fallback silenzioso dai lockfile, licenze token-level (`GPL`/`AGPL` anche miste) + `verifica_moduli.py --with-audit` online.
  - **`GOV-02` / `GOV-10` + Fix FIFO reale Antigravity (`dev/verifica_audit_subagent.py`):** fail-closed su `--expected-files "   "`, stop fallback `transcript_full.jsonl` 0 byte (padre/figli, salvo `--allow-compact-log`), blocco tool di scrittura sempre attivo + `--allow-shell` esplicito per `run_command` (subagent `research`), strict `call_id` invariato + **modalità FIFO Antigravity verificata per turno** (`1:1`, firma `exit_code`, `total_lines == disk_len`), validazione `brain_dir`, `utf-8-sig`, `is_error`, allowlist modelli, `deleted_files`, `--committed-only` su `ref...HEAD`, gate file binari (`--skip-binary`).
  - **`GOV-03` / `GOV-04` / `GOV-07` (`dev/check_ambiente.py`, `dev/ambiente_versioni.json`):** `exit 15` sopra `exit 20`, `DEV_ROOT_PACKAGES` da file, root pkg fail-closed, fence `~~~`/```` ```` ```` e rifiuto prerelease, SHA-256 LF lockfile, `[NON RILEVATO]` in `outdated`, exact match registro Windows, retry `os.replace`, snapshot rigenerato (`pytest 9.2.0`).
  - **`GOV-08` (`dev/chiudi_sessione.bat`):** stop immediato a `:SKIP_POST_CHECKS` su `SECRETS_OK=0`, `GOV_OK=0` o `check_ambiente.py` mancante; `ruff.exe` obbligatorio; guardia percorso `BACKOFFICE_CRUSCOTTO`.
  - **`GOV-09` / `GOV-15` (`tests/test_windows_batch_safety.py`, `dev/apri_officina.bat`, `.gitattributes`):** parser `) else (` inline, caret dispari (`^^)`), escape `^"`, CRLF obbligatorio sui `.bat`/`.cmd`, `FromBase64String` case-insensitive, verifica gate su `prepara`/`inizia`/`chiudi`; `.gitattributes` esteso a `*.py`/`*.txt`/`*.json` (`eol=lf`) e `*.ps1` (`eol=crlf`).
  - **`GOV-05` / `GOV-14`:** `STATO_CORRENTE.md` unica fonte viva quote con TTL (`>6h`/`>24h`), rimosso `/sessione` da `SALTA QUOTE`, documentate scritture `chiudi_sessione.bat` e `node --check` opzionale dev, rimossi numeri duplicati in `coda_ricerche.md`, corretto link `CODA_LAVORI.md:30` e stato/migrazione in `specifica_v0.1.2.md` e `specifica_sync_cifrato.md`.
- **Verifiche reali esterne su `CASA`:**
  - `dev/check_ambiente.py --verifica`: **`exit 0`** (governance `2026-12-30.2` allineata, 8/8 programmi `[OK]`).
  - `dev/verifica_audit_subagent.py` sul transcript reale `62fbd615-da39-4dbf-8296-2b01271a582b` (`--min-model xhigh --git-diff-base 00607f9~1 --committed-only --allow-shell`): **`gemini-helium-xhigh` su 17/17 turni**, **`File attesi mai letti: 0`**, **`9/9` file intatti `interi`**, e gli **`11` parziali/cresciuti** (+ `15` mismatch righe inclusi 4 file secondari fuori diff `00607f9`) corrispondono ai file legittimamente modificati *dopo* quell'audit.
- **`GLOBAL_GEMINI.md`:** invariato a `2026-12-30.2`.
- **Rinviati / congelati fino al dopo-`v0.2.0`:** `GOV-06`, `GOV-11..13`, `GOV-16..21` e `--require-hashes` (`T3-PREBETA`).

---

## ⏳ Da fare ora
1. **In chat fresca (`Gemini Helium (XHigh)`):** eseguire **`COM-21` reale su `feat/sync-cifrato` a lotti** *(A: Crypto/Transport/State, B: API/Upload/DPAPI, C: UI/Script/Test)* — **governance congelata, zero nuove regole**.
2. **Su `PC Ufficio`:** `git pull`, sequenza sicura copia `GLOBAL_GEMINI.md` (`2026-12-30.2`) e collaudo reale `DEV 8766`.

---

## ❓ Decisioni aperte
1. Screenshot quote fresco prima di avviare `COM-21` su `feat/sync-cifrato` se superate le `6h` da `2026-12-30 23:10`.
2. Dopo collaudo `PC Ufficio` e `COM-21` sul codice Sync cifrato: merge di `feat/sync-cifrato` verso `main` o prima migrazione controllata su `PROD`?
