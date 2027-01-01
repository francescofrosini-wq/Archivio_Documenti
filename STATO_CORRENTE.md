# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il 2026-12-31)*
- **Branch / Commit:** `feat/sync-cifrato` / `3a44061e94ffcee4a50130922494f956bf5a64c3` *(tag `v0.1.5` su `79b79b3`; **modifiche locali NON ancora committate**: `MIG-19` + `MIG-20` + `MIG-23` + `STATO_CORRENTE.md`, più diff CRLF/LF locale su `requirements.lock.txt`)*
- **Azioni extra fuori Git:** su `CASA`, `dev\check_ambiente.py --verifica` (`.venv`) **`exit 0`** — governance globale `%USERPROFILE%\.gemini\GEMINI.md` allineata (`v2026-12-30.2`, `SHA-256 LF: 3a33cab98df1...`) e tutti i programmi `[OK]`.

---

## 📍 Dove siamo
- **Aggiornato:** `2026-12-31 23:30` (`CASA` — **Chiusura sessione: `DEV 8766` spento, coda completata `3/3` con `0 errori`, `MIG-19` + `MIG-20` verdi `208/208` pytest, `MIG-23` annotata**)
- **Branch attivo:** `feat/sync-cifrato` (`HEAD=3a44061e94ffcee4a50130922494f956bf5a64c3`, allineato a `origin/feat/sync-cifrato` prima delle modifiche locali)
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(tag `v0.1.5` su `79b79b3`)*
- **Quota / Semaforo:** **`🟡 GIALLO` (`Low`/`Medium`)** *(rilevazione `2027-01-01 06:57` — Gemini: settimanale `21%` [reset `16h 11m`], 5h `100%`; Claude/GPT: settimanale `37%` [reset `2d 12h`], 5h `100%`; crediti overages OFF)*
- **Ambiente & Test (`CASA` `2026-12-31`):** `check_ambiente.py --verifica`: **`exit 0`** · `check_frontend_js.py`: **`17/17 OK`** · `Ruff`: **`All checks passed!`** · `pytest`: **`208 passed, 1 warning`** (`42.92s`).
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (Medium)`** per commit/push `MIG-19`+`MIG-20`+`MIG-23`, poi piccolo lotto **`MIG-14`** (`🗑️ Togli` / `⏭ Posticipa` su `IN_CODA`).

---

## ✅ Chiuso / Diagnosi fatta (`2026-12-31` sera — `CASA`)
- **Collaudo reale coda & split automatico (`DEV 8766`):**
  - `Coda completata: 3 file elaborati, 0 errori.` (`#6` `PLICO_9_9_test_5.pdf`, `#7` `PLICO_38_38_test_2 - Parte 2 di 2 (pag. 26-38).pdf`, `#8` `PLICO_38_38_test_2 - Parte 1 di 2 (pag. 1-25).pdf` — tutti **`COMPLETATO`**).
  - Confermato dal vivo che confermando l'avviso del precontrollo anche il secondo plico entra regolarmente in coda.
  - Chiarito che `Ctrl+F5` svuota solo la RAM locale del browser (precontrollo non ancora inviato), mentre la coda già confermata resta viva sul DB.
- **Implementati `MIG-19` + `MIG-20` in locale (pronti per commit & push):**
  - [zip_extractor.py](backend/ingestion/zip_extractor.py): estrazione locale sicura `.zip` (solo `.pdf`/`.xml`/`.p7m`, anti-*zip-bomb*, limiti file/byte/rapporto compressione, anti-*path traversal*, blocco symlink e `.zip` annidati, dedup omonimi).
  - [fatturapa_parser.py](backend/ingestion/fatturapa_parser.py) + [local_screening.py](backend/pipeline/local_screening.py): introdotto `FatturaPAMetadataError` per `<FileMetadati>` SDI (`METADATI_SDI`, informativo neutro, non errore critico rosso).
  - [upload_routes.py](backend/api/upload_routes.py): integrazione `.zip` + `METADATI_SDI` sia in `/precheck-batch` sia in `/upload-batch`.
  - [app.js](frontend/js/app.js) + [inbox_view.js](frontend/js/views/inbox_view.js): supporto `.zip` in upload/drag&drop, precontrollo **incrementale** (dedup `name+size+lastModified` + tasto `✕` per singola riga), nota informativa per `FileMetadati`/avvisi zip e colonna **`Tipo PDF` → `Tipo file`**.
  - [test_zip_extractor.py](tests/test_zip_extractor.py): `7` nuovi test automatici verdi (`pytest`: **`208 passed, 1 warning`**).
- **Annotata `MIG-23` in [docs/idee_e_promemoria.md](docs/idee_e_promemoria.md):** limiter morbido coda AI (`IN_CODA`), persistenza banner avanzamento dopo `Ctrl+F5` e regole overflow per *Watch Folder* (`V02-02`: presa a ondate, `_non_validi/`, `IN_ATTESA_AI`).
- **Collaudo reale Sync Cifrato bidirezionale chiuso (`UFFICIO → CASA` `DEV 8766`):** rilevata automaticamente `revisione #2` (`Apri Sync`) → ricevuta `Doc #54` FatturaPA `.xml` (`Perfetto`).
- **Verifica governance e ambiente `CASA`:** `dev\check_ambiente.py --verifica` → **`exit 0`** (`v2026-12-30.2`, `SHA-256 LF: 3a33cab98df1...`).

---

## ⏳ Da fare ora
1. **Commit & push su `feat/sync-cifrato`** delle modifiche locali già verificate (`MIG-19`, `MIG-20`, `MIG-23`, `STATO_CORRENTE.md` — escluso `requirements.lock.txt` se solo CRLF/LF).
2. **Prossimo lotto piccolo (`MIG-14`):** pulsanti **`🗑️ Togli`** e **`⏭ Posticipa`** sulle righe **`IN_CODA`** (+ visibilità banner live dopo `Ctrl+F5` di `MIG-23`).
3. **Lotto 2 `MIG-21` + `MIG-22` (`🟡 MEDIO`):** anteprima/stampa affiancata FatturaPA `.xml`/`.p7m` + `IN MODIFICA` vs `OK`, `Bobina` condizionale e Tab `/documenti`.
4. **Pulizia minore:** aggiornare [CRUSCOTTO_GLOBALE.md](CRUSCOTTO_GLOBALE.md) (ancora a `v0.1.4` / attesa `PC Ufficio`).

---

## ❓ Decisioni aperte
1. Alla riapertura: commit & push di `MIG-19`+`MIG-20`+`MIG-23` e poi partenza con **`MIG-14`**?
