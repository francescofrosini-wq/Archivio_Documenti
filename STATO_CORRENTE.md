# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il `2027-01-01`)*
- **Branch / Commit:** `feat/sync-cifrato` / `3b2ed12fd67f04ed778456a3606e62d747f0c968` *(tag `v0.1.5` su `79b79b3`; tutto pushato su `origin/feat/sync-cifrato` — escluso solo diff CRLF/LF locale su `requirements.lock.txt`)*
- **Azioni extra fuori Git:** su `CASA`, `dev\check_ambiente.py --verifica` (`.venv`) **`exit 0`** — governance globale `%USERPROFILE%\.gemini\GEMINI.md` allineata (`v2026-12-30.2`, `SHA-256 LF: 3a33cab98df1...`) e tutti i programmi `[OK]`. Al prossimo rientro su `PC Ufficio`, verificare allineamento `~/.gemini/GEMINI.md`.

---

## 📍 Dove siamo
- **Aggiornato:** `2027-01-01 07:35` (`CASA` — **Chiusi e pushati `MIG-19`, `MIG-20`, `MIG-14`, `MIG-21`, `MIG-22` + banner/nota `MIG-23` + allineamento `CRUSCOTTO_GLOBALE.md`**)
- **Branch attivo:** `feat/sync-cifrato` (`HEAD=3b2ed12fd67f04ed778456a3606e62d747f0c968`, allineato a `origin/feat/sync-cifrato`)
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(tag `v0.1.5` su `79b79b3`)*
- **Quota / Semaforo:** **`🟡 GIALLO` (`Low`/`Medium`)** *(rilevazione `2027-01-01 06:57` — Gemini: settimanale `21%` [reset `16h 11m`], 5h `100%`; Claude/GPT: settimanale `37%` [reset `2d 12h`], 5h `100%`; crediti overages OFF)*
- **Ambiente & Test (`CASA` `2027-01-01`):** `check_frontend_js.py`: **`17/17 OK`** · `Ruff`: **`All checks passed!`** · `pytest`: **`214 passed, 1 warning`** (`32.24s`).
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (Medium)`** per collaudo reale su `DEV 8766` di `.zip`, `FileMetadati`, `Posticipa`, preview `.xml` e Tab `/documenti`.

---

## ✅ Chiuso / Diagnosi fatta (`2027-01-01` mattina — `CASA`)
- **`de3b3a0` — `MIG-19` + `MIG-20` + nota `MIG-23`:**
  - Estrazione locale sicura `.zip` (`backend/ingestion/zip_extractor.py`, anti-*zip-bomb*, anti-*path traversal*, blocco `.zip` annidati, `7` test in `tests/test_zip_extractor.py`).
  - Gestione neutra `<FileMetadati>` SDI (`METADATI_SDI`), precontrollo incrementale con `✕`, colonna `Tipo file`.
  - Nota `MIG-23` in [docs/idee_e_promemoria.md](docs/idee_e_promemoria.md).
- **`518d92a` — `MIG-14` + banner ultimo esito `MIG-23`:**
  - Stato **`POSTICIPATO`** (zero migrazioni DB) con `defer_job_in_queue()`, `resume_deferred_job()`, `discard` consentito anche da `POSTICIPATO`.
  - Rotte `POST /api/jobs/{job_id}/defer` e `POST /api/jobs/{job_id}/resume`; campo `activity` esposto in `GET /api/queue`.
  - Pulsanti **`⏭ Posticipa`** / **`▶ Rimetti in coda`**, badge `N posticipati`, banner `#queueActivityNotice` visibile anche dopo `Ctrl+F5` (`3` test in `tests/test_job_queue_defer.py`).
- **`3b2ed12` — `MIG-21` + `MIG-22` (Lotto 2 core):**
  - Generatore HTML stampabile (`@media print`) per FatturaPA `.xml`/`.p7m` (`backend/ingestion/fatturapa_preview.py`, tutto escapato anti-XSS, zero script).
  - Rotta `GET /api/documents/{doc_id}/preview` con header `CSP` restrittivo (`default-src 'none'; style-src 'unsafe-inline'`) e `X-Content-Type-Options: nosniff`.
  - Preview HTML in `<iframe sandbox="">` + apri/stampa per `.xml`/`.p7m` al posto di PDF.js.
  - Striscia stato scheda chiara (`🔒 Sola lettura` / `✅ Sbloccato (nessuna modifica)` / `✏️ Modifiche non salvate`), pulsante `🧵 Bobina` nascosto su fatture/note credito senza bobine, Tab rapidi per Tipo su `/documenti` (`3` test in `tests/test_fatturapa_preview.py`).
- **Allineato [CRUSCOTTO_GLOBALE.md](CRUSCOTTO_GLOBALE.md)** a `v0.1.5` e stato reale collaudo Sync cifrato.

---

## ⏳ Da fare ora
1. **Collaudo reale su `DEV 8766`** di: `.zip`, `FileMetadati` SDI, `⏭ Posticipa` / `▶ Rimetti in coda`, banner esito dopo `Ctrl+F5`, anteprima HTML `.xml`/`.p7m`, striscia stato scheda, `Bobina` condizionale e Tab `/documenti`.
2. **Opzionale (`MIG-21` fase 2):** scelta fogli di stile XSL (ministeriale/AssoSoftware/personalizzato) in `/impostazioni`.
3. **Prima del rilascio / merge principale:** audit `COM-21` (in contesto fresco con modello minimo richiesto).

---

## ❓ Decisioni aperte
1. Avviare subito il collaudo reale su `DEV 8766` oppure fermarsi in pausa?
