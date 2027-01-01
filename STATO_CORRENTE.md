# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il `2027-01-01`)*
- **Branch / Commit:** `feat/sync-cifrato` / `9a58b41` *(tag `v0.1.5` su `79b79b3`; pushato su `origin/feat/sync-cifrato`; escluso solo diff CRLF/LF locale su `requirements.lock.txt`)*
- **Azioni extra fuori Git:** su `CASA`, `dev\check_ambiente.py --verifica` (`.venv`) **`exit 0`** — governance globale `%USERPROFILE%\.gemini\GEMINI.md` allineata (`v2026-12-30.2`, `SHA-256 LF: 3a33cab98df1...`). Al prossimo rientro su `PC Ufficio`, verificare allineamento `~/.gemini/GEMINI.md`.

---

## 📍 Dove siamo
- **Aggiornato:** `2027-01-01 10:54` (`CASA` — **Chiusi `MIG-24`, `MIG-25` (Passo 1 documento) e `MIG-26` con verifica automatica `220/220` + live su Chrome `DEV 8766`**)
- **Branch attivo:** `feat/sync-cifrato`
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(tag `v0.1.5` su `79b79b3`)*
- **Quota / Semaforo:** **`🟡 GIALLO` (`Low`/`Medium`)** *(rilevazione `2027-01-01 09:13` — Gemini: settimanale `18%` [reset `13h 56m`], 5h `88%` [reset `3h`]; Claude/GPT: settimanale `37%` [reset `2d 10h`], 5h `100%`; crediti overages OFF)*
- **Ambiente & Test (`CASA` `2027-01-01`):** `check_frontend_js.py`: **`18/18 OK`** · `Ruff`: **`All checks passed!`** · `pytest`: **`220 passed, 1 warning`** · **Chrome live `DEV 8766`**: `/cestino` + `/documenti/102` OK (zero errori console).
- **Server DEV (`8766`):** **acceso** (su `http://127.0.0.1:8766`, dati isolati `ArchivioDocumentiPro_DEV`). `PROD` (`8765`) e Sync legacy intatti.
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
- **Nuovi promemoria annotati:** `MIG-24` (Cestino e duplicati ricaricati), `MIG-25` (salvataggio automatico / bozze anti-crash a livello di progetto), `MIG-26` (UX `Salva e blocca` + banner/ripristino snapshot XML), `DEV-15` (sistema informativo verso il cliente).

---

## ⏳ Da fare ora
1. **Prossima discussione UX/Prodotto:** `MIG-24` (Cestino e duplicati ricaricati), `MIG-25` (autosave anti-crash), `MIG-26` (`Salva e blocca` + banner/ripristino snapshot XML), `DEV-15` (sistema informativo verso il cliente).
2. **Fase 2 `MIG-21b`:** menu di selezione modello visualizzazione FatturaPA (default / AssoSoftware / XSL personalizzato in `/impostazioni`).
3. **Prima del rilascio / merge principale:** audit **`COM-21`** (contesto fresco, modello minimo richiesto).

---

## ❓ Decisioni aperte
1. Da quale tema vuoi ripartire (`MIG-24` Cestino, `MIG-25` autosave, `MIG-26` Salva/Blocca & snapshot, `DEV-15` messaggi cliente, oppure `MIG-21b` modelli XML)?
