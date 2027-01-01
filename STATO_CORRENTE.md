# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per avviare o riprendere una sessione basta scrivere: **`APRI SESSIONE`**. Per preparare la chiusura: **`CHIUDI SESSIONE`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il `2027-01-01`)*
- **Branch / Commit:** `feat/sync-cifrato` / `9ab9165` *(pushato su `origin/feat/sync-cifrato`)*
- **Azioni extra fuori Git:** Su `CASA`: `~/.gemini/GEMINI.md` aggiornato a **`v2027-01-01.5`** (backup `.bak`) e pre-commit attivo (`core.hooksPath=.githooks`, `check_ambiente.py --verifica` exit `0`). Su `UFFICIO`: (1) copiare `docs/governance/GLOBAL_GEMINI.md` **`v2027-01-01.5`** in `~/.gemini/GEMINI.md` (con backup `.bak` e `check_ambiente.py --verifica`); (2) spegnere la **telemetria** (`OFF`); (3) lanciare `python dev/controllo_commit.py --installa` (simulazione) e poi `--installa --write`.

---

## 📍 Dove siamo
- **Aggiornato:** `2027-01-01 19:43` (`CASA` — **Chiuso e pushato blocco C1+C1b controllo pre-commit e lucchetti `deny`; prossimo passo: progettare Kit postazione**)
- **Branch attivo:** `feat/sync-cifrato`
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(tag `v0.1.5` su `79b79b3`)*
- **Quota / Semaforo:** **`🟢 VERDE`** *(rilevazione `2027-01-01 18:57` — Piano `Google AI Ultra`; Gemini: settimanale `99%` [reset `6d 23h`], 5h `99%` [reset `4h 58m`]; Claude/GPT: settimanale `100%`, 5h `100%`; crediti AI: `1708`, overages da verificare manualmente [pallino a destra])*
- **Ambiente & Test (`CASA` `2027-01-01 19:42`):** `pytest -q` (via pre-commit reale): **`413 passed, 1 warning`** · `ruff check .`: **`All checks passed!`** · anti-segreti: **`[OK]`** · `check_ambiente.py --verifica`: **`exit 0` (`v2027-01-01.5`, pre-commit attivo)**
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (High)`** per progettazione kit postazione (criteri d'ufficio con il revisore prima del codice) e riallineamento `~/.gemini/GEMINI.md` (`v2027-01-01.5`).

---

## ✅ Chiuso / Diagnosi fatta (`2027-01-01` — `CASA`)
- **`97914fc`:** Blocco 3a governance chiuso (`test_file_size_ratchet.py` portabile + `file_size_baseline.json` + promemoria `DEV-17`).
- **`fc2f176`:** Blocco G1 governance chiuso e pushato (`GLOBAL_GEMINI.md` `v2027-01-01.3`, `AGENTS.md`, `piano_b.md`, `flusso_rilascio_e_sessioni.md`, `regole_sviluppo_standard.md`, allineamento `APRI SESSIONE`/`CHIUDI SESSIONE`).
- **`58aeff6` (Blocco G2 lucchetti `.agents/` — pushato su `origin/feat/sync-cifrato`):**
  - Lucchetti automatici in `.agents/` (`hooks.json`, `hook_common.py`, `hook_pre_invocation.py`, `hook_pre_tool_use.py`, `hook_session_start.py`, `shell_guard.py`) per comandi esatti, perimetro revisore fail-closed, soglie modello su audit e controllo mutazioni da terminale (`powershell`, `cmd`, `git`, Python inline via AST).
  - Aggiornati `dev/verifica_audit_subagent.py`, `tests/test_verifica_audit_delegation.py` e `tests/test_hooks_lucchetti.py`.
  - Chiusa revisione G2 con test in `tests/accettazione/test_accettazione_g2_lucchetti.py` e `test_accettazione_g2b_lucchetti.py`, ricevuta verde in `docs/revisioni/ricevuta_G2b_lucchetti_2027-01-01.md` (Claude Opus High) e firma Gemini XHigh.

- **`7d9020b` (Blocco G3 governance — pushato su `origin/feat/sync-cifrato`):**
  - Aggiornati `docs/governance/GLOBAL_GEMINI.md` (`v2027-01-01.4`), `regole_sviluppo_standard.md` (sezione *Lucchetti automatici (`.agents/`)* con i 5 limiti noti e divieti, `STATO_CORRENTE.md` e note `Promemoria:` sotto `AUTORIZZO`), `flusso_rilascio_e_sessioni.md` (ricevuta verde obbligatoria prima di commit/merge sui blocchi sottoposti a revisione, ricevute superate marcate `SOSPESA`).
  - Creato `docs/governance/template_ricevuta_revisione.md`, aggiunto `DEV-18` (`verifica_ricevuta`) in `docs/idee_e_promemoria.md`.
  - Chiusa revisione G3 con `tests/accettazione/test_accettazione_g3_governance.py` (`33 passed`) e ricevuta verde in `docs/revisioni/ricevuta_G3_governance_2027-01-01.md` (Claude Opus High).

- **`35c25ca` (Micro-fix R1 cambio postazione senza sorprese — pushato su `origin/feat/sync-cifrato`):**
  - `dev/inizia_sessione.bat`: `:LOCAL_DIRTY` salta a `:END_ERR` (stop immediato) e `:END_ERR` stampa `[BLOCCO] PC NON PRONTO`.
  - `dev/chiudi_sessione.bat`: controlli `git status --porcelain` e `git log @{u}..HEAD --oneline` con esito `PUOI SPEGNERE` solo se tutto verde, salvato e inviato (altrimenti `NON SPEGNERE` exit `1`); rimossi `--snapshot`/`--aggiorna-lock` e `report_tempi_risorse.py` (resta backup serale Cassaforte).
  - `GLOBAL_GEMINI.md` (`v2027-01-01.5`), `regole_sviluppo_standard.md` (§2.3), `flusso_rilascio_e_sessioni.md`: `STATO_CORRENTE.md` aggiornata (con `AUTORIZZO`) e salvata subito con un proprio `commit + push`; `report_tempi_risorse.py` lanciato dalla chat prima del commit finale.
  - Chiusa revisione R1 con `tests/accettazione/test_accettazione_r1_micro_postazione.py` (`11 passed`) e ricevuta verde in `docs/revisioni/ricevuta_R1_micro_postazione_2027-01-01.md` (Claude Opus High).

- **`9ab9165` (Blocco C1+C1b controllo pre-commit e lucchetti `deny` — pushato su `origin/feat/sync-cifrato`):**
  - Creati `.githooks/pre-commit` (LF, fail-closed), `dev/controllo_commit.py` (`test`, `ruff`, `segreti`, `--installa` `--dry-run`/`--write`) e `.agents/commit_guard.py` (`--no-verify`/`--no-v*`/`-n`, `core.hooksPath`, `remove/rename-section core`, `-EncodedCommand`, `GIT_CONFIG_*`); aggiunto `.githooks/* text eol=lf` in `.gitattributes`.
  - `.agents/hook_pre_tool_use.py`: eliminati tutti i `force_ask` (solo `deny`); `dev/check_ambiente.py` (`1017` ≤ `1051`): `verifica_controllo_commit(root)` e `exit 25` prioritario su `10` (dopo `15` governance). Aggiornati `regole_sviluppo_standard.md` §2.5/§4 e `tests/test_hooks_lucchetti.py`.
  - Chiusa revisione C1+C1b con `test_accettazione_c1_controllo_commit.py` + `test_accettazione_c1b_correzioni.py` (`53 passed` fuori sandbox) e ricevuta verde in `docs/revisioni/ricevuta_C1_controllo_commit_2027-01-01.md` (Gemini Helium XHigh); primo commit reale superato con hook attivo (`413 passed`).
- **Decisioni prese (`2027-01-01` — utente):**
  - **Base versioni:** la decide solo l'utente (comando esplicito + `AUTORIZZO`).
  - **Tappa `T1a-v0.1.1`:** spostata dal `2027-01-05` al **`2027-01-08`** in `CRUSCOTTO_GLOBALE.md` e `docs/obiettivi_progetto.json`.
  - **Abbonamento / Privacy:** scelta di **Ultra 5x** e **telemetria `OFF`** (da spegnere anche su `UFFICIO`).

---

## ⏳ Da fare ora
1. **Allineamento locale su `UFFICIO`:** copiare `docs/governance/GLOBAL_GEMINI.md` `v2027-01-01.5` in `~/.gemini/GEMINI.md`, spegnere la telemetria (`OFF`) e lanciare `python dev/controllo_commit.py --installa` (simulazione) e poi `--installa --write` (`CASA` già allineato a `exit 0`).
2. **Kit postazione (strada A, decisa dall'utente):** aprire una chat nuova con **`RUOLO REVISORE`** e scrivere *"progettiamo il kit postazione"*. Punti di partenza in `docs/revisioni/ricevuta_R1_micro_postazione_2027-01-01.md` §4 e `ricevuta_C1_controllo_commit_2027-01-01.md` §4: messaggi chiari per `exit 25` nei `.bat`, cruscotto BackOffice, riuso di `dev/kit_emergenza_pc`, librerie identiche con rimozione extra, copia automatica delle regole globali, falso allarme Inno Setup, impronte pacchetti.
3. **Prossima discussione UX/Prodotto:** `MIG-24` (Cestino e duplicati ricaricati), `MIG-25` (autosave anti-crash), `MIG-26` (`Salva e blocca` + banner/ripristino snapshot XML), `DEV-15` (sistema informativo verso il cliente).
4. **Fase 2 `MIG-21b`:** menu di selezione modello visualizzazione FatturaPA (default / AssoSoftware / XSL personalizzato in `/impostazioni`).
5. **Prima del rilascio / merge principale:** verifica del revisore esterno (più pre-controllo interno `COM-21`).

---

## ❓ Decisioni aperte
1. **Kit postazione (domanda aperta):** con cosa sono fatti e come si avviano `Archivio_BackOffice` e `Rapportini`?
2. **`MIG-25` (congelato in attesa di risposta):**
   - `settings_view.js`: lista bianca esplicita dei soli campi non sensibili (consigliata) vs regex `SENSITIVE_KEY_RE`?
   - Confermare se includere verifica browser `DEV 8766` di `T25-03` (`Ripristina bozza` + Undo/Redo) e `T25-06` (conflitto `updated_at`) prima di `AUTORIZZO`.
3. **A seguire dopo G1–G3:** decidere se portare `3a` + `G1–G3` su `main` (cherry-pick), poi allineare `Archivio_BackOffice` (`3b`) e `Rapportini` (`3c`).
