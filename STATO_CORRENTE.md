# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per avviare o riprendere una sessione basta scrivere: **`APRI SESSIONE`**. Per preparare la chiusura: **`CHIUDI SESSIONE`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il `2027-01-01`)*
- **Branch / Commit:** `feat/sync-cifrato` / `97914fc` *(modifiche locali non committate: Blocco G1 governance — `GLOBAL_GEMINI.md` `v2027-01-01.3`, `flusso_rilascio_e_sessioni.md`, `regole_sviluppo_standard.md`, `AGENTS.md`, `piano_b.md`, allineamento `APRI SESSIONE`/`CHIUDI SESSIONE`)*
- **Azioni extra fuori Git:** Su `CASA`: `~/.gemini/GEMINI.md` aggiornato a `v2027-01-01.3` (con `.bak` e `check_ambiente.py --verifica` exit `0`). Sull'altro PC: copiare `GLOBAL_GEMINI.md` `v2027-01-01.3` in `~/.gemini/GEMINI.md` (con `.bak` e `check_ambiente.py --verifica`).

---

## 📍 Dove siamo
- **Aggiornato:** `2027-01-01 14:40` (`CASA` — **Chiuso Blocco G1 governance; fermo al punto di revisione prima di Blocco G2 e commit**)
- **Branch attivo:** `feat/sync-cifrato`
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(tag `v0.1.5` su `79b79b3`)*
- **Quota / Semaforo:** **`🟡 GIALLO` (`Low`/`Medium`)** *(rilevazione `2027-01-01 11:40` — Gemini: settimanale `18%` [reset `11h 28m`], 5h `88%` [reset `32m`]; Claude/GPT: settimanale `37%` [reset `2d 7h`], 5h `100%`; crediti overages OFF)*
- **Ambiente & Test (`CASA` `2027-01-01`):** `pytest -q`: **`230 passed, 1 warning`** · `ruff check .`: **`All checks passed!`** · `check_ambiente.py --verifica`: **`exit 0` (`v2027-01-01.3`)**
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (High)`** per revisione Blocco G1 o esecuzione **Blocco G2** (lucchetti automatici `.agents/` + test).

---

## ✅ Chiuso / Diagnosi fatta (`2027-01-01` — `CASA`)
- **`97914fc`:** Blocco 3a governance chiuso (`test_file_size_ratchet.py` portabile + `file_size_baseline.json` + promemoria `DEV-17`).
- **Blocco G1 governance (locale, non committato):**
  - `docs/governance/GLOBAL_GEMINI.md` aggiornato a `v2027-01-01.3` con **Tabella comandi unica** (9 comandi MAIUSCOLI da soli su una riga + regole `SEGUE`/`FINE`/`STOP`), promemoria `STATO_CORRENTE.md` post `commit+push` e verifica reale all'`APRI SESSIONE`, sezione **Revisore esterno** (`RUOLO REVISORE`) e **Flusso test del revisore** con 4 fermate obbligatorie.
  - Backup `~/.gemini/GEMINI.md.bak` e copia in `~/.gemini/GEMINI.md`, con `check_ambiente.py --verifica` (`exit 0`).
  - `docs/governance/flusso_rilascio_e_sessioni.md` e `docs/governance/regole_sviluppo_standard.md` aggiornati (`COM-21` semplificato alle sole 7 verifiche fisse senza lotti/KB obbligatori, nessuna duplicazione tabella comandi).
  - Creati `AGENTS.md` e `docs/governance/piano_b.md` (ordine `a` → `b` → `c` in linguaggio da ufficio, zero console).
  - Sostituiti i vecchi comandi di sessione minuscoli con `APRI SESSIONE`/`CHIUDI SESSIONE` in tutti i documenti e script attivi (`GEMINI.md`, `STATO_CORRENTE.md`, `template_STATO_CORRENTE.md`, `procedura_casa_ufficio.md`, `coda_ricerche.md`, `dev/inizia_sessione.bat`, `dev/chiudi_sessione.bat`).

---

## ⏳ Da fare ora
1. **Revisione Blocco G1 + eventuale commit**, poi **Blocco G2** (lucchetti automatici `.agents/` + test, modello `High`) e **Blocco G3** (ricevuta di revisione obbligatoria + `tests/accettazione/`).
2. **Prossima discussione UX/Prodotto:** `MIG-24` (Cestino e duplicati ricaricati), `MIG-25` (autosave anti-crash), `MIG-26` (`Salva e blocca` + banner/ripristino snapshot XML), `DEV-15` (sistema informativo verso il cliente).
3. **Fase 2 `MIG-21b`:** menu di selezione modello visualizzazione FatturaPA (default / AssoSoftware / XSL personalizzato in `/impostazioni`).
4. **Prima del rilascio / merge principale:** verifica del revisore esterno (più pre-controllo interno `COM-21`).

---

## ❓ Decisioni aperte
1. **`MIG-25` (congelato in attesa di risposta):**
   - `settings_view.js`: lista bianca esplicita dei soli campi non sensibili (consigliata) vs regex `SENSITIVE_KEY_RE`?
   - Confermare se includere verifica browser `DEV 8766` di `T25-03` (`Ripristina bozza` + Undo/Redo) e `T25-06` (conflitto `updated_at`) prima di `AUTORIZZO`.
2. **A seguire dopo G1–G3:** decidere se portare `3a` + `G1–G3` su `main` (cherry-pick), poi allineare `Archivio_BackOffice` (`3b`) e `Rapportini` (`3c`).
