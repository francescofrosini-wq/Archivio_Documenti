# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il `2027-01-01`)*
- **Branch / Commit:** `feat/sync-cifrato` / `c1c0162` *(tag `v0.1.5` su `79b79b3`; modifiche locali non committate: Blocco 3a `test_file_size_ratchet.py` + `file_size_baseline.json` + `DEV-17` in `docs/idee_e_promemoria.md` + `STATO_CORRENTE.md`)*
- **Azioni extra fuori Git:** Copiare GLOBAL_GEMINI.md v2027-01-01.2 in ~/.gemini/GEMINI.md sull'altro PC (con .bak e check_ambiente.py --verifica).

---

## 📍 Dove siamo
- **Aggiornato:** `2027-01-01 13:19` (`CASA` — **Chiuso Blocco 3a governance: ratchet righe portabile; fermo prima di commit/push; `DEV-17` annotato**)
- **Branch attivo:** `feat/sync-cifrato`
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(tag `v0.1.5` su `79b79b3`)*
- **Quota / Semaforo:** **`🟡 GIALLO` (`Low`/`Medium`)** *(rilevazione `2027-01-01 11:40` — Gemini: settimanale `18%` [reset `11h 28m`], 5h `88%` [reset `32m`]; Claude/GPT: settimanale `37%` [reset `2d 7h`], 5h `100%`; crediti overages OFF)*
- **Ambiente & Test (`CASA` `2027-01-01`):** `test_file_size_ratchet.py`: **`10 passed in 1.75s`** (`373` righe) · `Ruff` su test ratchet: **`All checks passed!`** · `--dry-run` baseline: **invariata (`35` voci, `0` aumenti)** · suite precedente: `check_frontend_js.py` `18/18 OK`, `pytest` `220 passed, 1 warning`.
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (Medium)`** per discutere `MIG-24` (Cestino), `MIG-25` (autosave anti-crash), `MIG-26` (`Salva e blocca` + banner/ripristino snapshot), `DEV-15` (sistema informativo cliente) oppure fase 2 `MIG-21b` (modelli XML/XSL).

---

## ✅ Chiuso / Diagnosi fatta (`2027-01-01` — `CASA`)
- **`de3b3a0`:** `MIG-19` (estrazione `.zip` sicura) + `MIG-20` (`METADATI_SDI`, precontrollo incrementale, `Tipo file`) + nota `MIG-23`.
- **`518d92a`:** `MIG-14` (`POSTICIPATO` / `⏭ Posticipa` / `▶ Rimetti in coda`) + banner ultimo esito coda dopo `Ctrl+F5` (`MIG-23`).
- **`3b2ed12`:** `MIG-21` core (preview HTML FatturaPA `.xml`/`.p7m` con CSP) + `MIG-22` (striscia stato chiara, `Bobina` condizionale, Tab rapidi `/documenti`).
- **`8de2ee8`:** allineati [CRUSCOTTO_GLOBALE.md](CRUSCOTTO_GLOBALE.md) e [STATO_CORRENTE.md](STATO_CORRENTE.md) a `v0.1.5`.
- **`ba179ee`:** auto-lock XML/P7M valido `OK` + tasti separati `🖨️ Stampa` / `↗` + riquadro verde **`✅ Elaborato subito in locale`** con link diretti in `/ingresso` + promemoria **`DEV-13`** (*"costo AI zero"* da ripulire pre-Beta).
- **`51bff0e`:** banner giallo solo a video per XML modificato (`no-print`), `Annulla`/`Salva` disabilitati se `isDirty === false`, `🔒 Blocca` / `🔒 Salva e blocca`, frecce basse `◀`/`▶`, cestino `🗑️` su riga `/documenti` + promemoria **`DEV-14`**.
- **Blocco `DEV-14` (`2027-01-01`):** Undo/Redo puntuale locale (`200` passi, icone SVG `↺`/`↻`, `Ctrl+Z`/`Ctrl+Y`, listener `#righeTbody` unici), footer riordinato (`↺ ↻ | Salva | Blocca | ◀ ▶` con `min-width` fisso su `#btnSaveAndLock`), toast spostati in alto a destra (`pointer-events: none`), stampa XML in nuova scheda, conferma `acknowledge_notes` unificata ed esplicita su `🔒 Blocca` / `🔒 Salva e blocca`, rimosso falso `motivo_revisione` sulle FatturePA `OK` (con retrocompatibilità backend/frontend per doc già importati), preservata cronologia `↺`/`↻` dopo `💾 Salva`.
- **Nuovi promemoria annotati:** `MIG-24` (Cestino e duplicati ricaricati), `MIG-25` (salvataggio automatico / bozze anti-crash a livello di progetto), `MIG-26` (UX `Salva e blocca` + banner/ripristino snapshot XML), `DEV-15` (sistema informativo verso il cliente), **`DEV-17`** (proteggere `excluded_files`/`excluded_dirs` in `file_size_baseline.json` con parere `COM-21`).
- **Blocco 3a governance (`2027-01-01`, non ancora committato):** `tests/test_file_size_ratchet.py` (`373` righe, portabile, scansione da radice, `excluded_files`/`excluded_dirs` dal JSON, controllo rosso `0` file + test dedicato, skip dirs tecniche fisse) e `tests/file_size_baseline.json` (rimossa `scanned_dirs`, aggiunta `excluded_dirs: []`, `35` voci invariate). Verifiche `ruff`, `pytest` (`10 passed`), `--dry-run` verdi.

---

## ⏳ Da fare ora
1. **Commit/push Blocco 3a (in pausa):** confermare se committare/pushare `tests/test_file_size_ratchet.py`, `tests/file_size_baseline.json`, `docs/idee_e_promemoria.md` (`DEV-17`) e `STATO_CORRENTE.md` — e se replicare il test negli altri progetti.
2. **Prossima discussione UX/Prodotto:** `MIG-24` (Cestino e duplicati ricaricati), `MIG-25` (autosave anti-crash), `MIG-26` (`Salva e blocca` + banner/ripristino snapshot XML), `DEV-15` (sistema informativo verso il cliente).
3. **Fase 2 `MIG-21b`:** menu di selezione modello visualizzazione FatturaPA (default / AssoSoftware / XSL personalizzato in `/impostazioni`).
4. **Prima del rilascio / merge principale:** audit **`COM-21`** (contesto fresco, modello minimo richiesto).

---

## ❓ Decisioni aperte
1. **`MIG-25` (congelato in attesa di risposta):**
   - `settings_view.js`: lista bianca esplicita dei soli campi non sensibili (consigliata) vs regex `SENSITIVE_KEY_RE`?
   - Confermare se includere verifica browser `DEV 8766` di `T25-03` (`Ripristina bozza` + Undo/Redo) e `T25-06` (conflitto `updated_at`) prima di `AUTORIZZO`.
2. **A seguire nella sequenza `MIG`:** `MIG-26b`, `MIG-21b`, `MIG-23`, poi `DEV-15`.
