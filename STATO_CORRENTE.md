# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico).
> All'apertura di ogni nuova chat (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per riprendere basta scrivere: **`ripartiamo`**. Per mettere in pausa: **`pausa`**.

---

## 📍 Dove siamo
- **Aggiornato:** 2026-12-29 14:20 (PC Ufficio — **sessione chiusa, pronto per ripresa a CASA**)
- **Stato operativo:** **`v0.1.4` CHIUSA, COLLAUDATA SU `DEV 8766`, COMMITTATA, TAGGATA (`v0.1.4`) E PUSHATA SU `fix/v0.1.4`**
- **Branch attivo:** `fix/v0.1.4`
- **Versione app / Schema DB:** `v0.1.4` / `SCHEMA_VERSION = 6` *(zero migrazioni DB)*
- **Stato test & qualità:** `84/84` pytest verdi (incluso guardiano `tests/test_frontend_form_a11y.py`) · `Ruff`: OK · JS frontend: OK (`node --check`) · licenze: `0` GPL/AGPL (`certifi` MPL 2.0) · **⚠️ `pip-audit`: `pillow 13.0.0` → `CVE-2026-137940` (nessuna fix version pubblicata)**
- **Server DEV (`8766`):** **spento** per chiusura sessione. DB `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV` (`23` doc, `PLICO_21_27_test_4.pdf`) e reale `ArchivioDocumentiPro` (`34` doc) **esportati su Dropbox in 2 sottocartelle separate**:
  - `Z:\Lavoro Dropbox\AVR\AVR DOCUMENTI\DB_CONDIVISO_ARCHIVIO_DOCUMENTI\PRODUZIONE` (`34` doc, `115` file, `v0.1.4 / schema v6`)
  - `Z:\Lavoro Dropbox\AVR\AVR DOCUMENTI\DB_CONDIVISO_ARCHIVIO_DOCUMENTI\TEST_DEV` (`23` doc, `65` file, `v0.1.4 / schema v6`)
  - *(Vecchio snapshot `v0.1.0` da `18` doc lasciato intatto nella radice come backup storico.)*
- **Modello consigliato per prossima chat (PC Casa):**
  - **`Gemini Helium (Medium)`** per aprire branch `fix/v0.1.5` e implementare `MIG-14` + pagine continuazione `0` righe + coerenza `#48`.
  - **`Gemini Helium (High)`** per audit `pillow CVE-2026-137940`, audit sicurezza codice o spacchettamento `GEMINI.md` / Kit Standard Progetti.

---

## ✅ Chiuso / Diagnosi fatta (2026-12-29)
- **Patch `v0.1.4` completata e rilasciata (`84/84` pytest, `Ruff` OK, `JS_CHECK_OK`):**
  - `backend/api/upload_routes.py`: template matching e `record_template_outcome` per singolo documento (zero contaminazione cross-fornitore su plichi misti).
  - `backend/pipeline/pdf_splitter.py`: split pagina-per-pagina esteso ai PDF `MISTO` in modalità `AUTO`.
  - `backend/pipeline/prompts.py`: aggiunta regola `10) COMPLETEZZA RIGHE` anti-troncamento.
  - `backend/pipeline/scan_quality.py`: nomi parti leggibili ` - Parte X di Y (pag. a-b).pdf`.
  - `frontend/js/app.js`: fix drag & drop (`dragenter`, `dropEffect`, reset `#dragOverlay` su `blur`/`focus`/`visibilitychange`/`Escape`) + polling adattivo (`2,5s` attivo, `15s` inattivo, fermo a scheda nascosta).
  - `frontend/js/views/inbox_view.js`: bottone `Metti in coda in attesa` con `AI: OFF` + guardia uscita/refresh su precontrollo.
  - `frontend/js/views/settings_view.js`, `document_detail_view.js`, `theme.css`, `ui_helpers.js`: popup chiave AI snello + redirect `/ingresso`, nota inline *Reset Archivio*, preset **`Contrasto pannelli (Scuro)`** (`Morbido · Standard · Alto contrasto`), normalizzati tutti i 10 campi senza `id`/`name`, aggiunto `username` hidden su `#apiKeyForm` e test guardiano permanente `tests/test_frontend_form_a11y.py`.
  - `GEMINI.md`: aggiunte regole nome completo del modello/agente + standard campi form (`test_frontend_form_a11y.py`).
  - `docs/idee_e_promemoria.md`: salvati `DEV-09` (`plico_X_Y_test_Z`) e `MIG-14` (`Ferma coda`, `Togli`, chiarezza Precontrollo, barra % reale + cronometro secondi).
  - `docs/registro_tempi_dati.json`: registrata spesa privata `Licenza software Hu_Mic Client (spesa privata)` (`22,00 €`).
- **Collaudi reali superati su `DEV 8766`:**
  - **`PLICO_9_9_test_5.pdf` (`PL-20261229-1401-DF54`):** **`9/9`** distinti (`7 OK`, `1 DDT CIECO` Wurth, `1 DA_REVISIONARE` MEF, **`0 SQUADRATURE`**), `9/9` `tpl=None`, `Bricoman` **`21` righe** (`244,86 €` vs `244,88 €`), `QUA.D.R.A.` **`7` righe**.
  - **`PLICO_21_27_test_4.pdf` (`PL-20261229-1414-BADB`):** **`2/2` job `COMPLETATO`**, contaminazione `Comoli` **azzerata** (solo i `7` DDT Comoli con `tpl=1`, tutti gli altri `16` doc con `tpl=None`). Righe esplose: `Comoli 26PR005232` `1→3` (`8,01 €` `OK`), `Comoli 26PR003372` `1→16` (`calc=398,80 €`), `Pancani 26/10254` `1→33` (`679,37 €`), `Comoli 26SE322853` `1→13`, `Comoli 26SE199820` `1→4`, `Comoli 26SE199708` `1→22`, `QUA.D.R.A. 1270` `1→4`.
  - **Smoke test browser:** `/impostazioni` e `/ingresso` con `0` errori JS, zero spam `/api/queue` a riposo, contrasto Dark verificato.

---

## ⏳ Da fare ora (stasera a CASA — nuova chat fresca)
1. Fare **`git pull`** (branch `fix/v0.1.4` + tag `v0.1.4`). In **Impostazioni → Sync** puntare una sola volta:
   - app reale (`8765`) → `...\DB_CONDIVISO_ARCHIVIO_DOCUMENTI\PRODUZIONE` → *Importa da Sync*;
   - app prova (`DEV 8766`) → `...\DB_CONDIVIO_ARCHIVIO_DOCUMENTI\TEST_DEV` → *Importa da Sync*.
2. **Aprire `v0.1.5` (branch dedicato):**
   - `MIG-14`: `⏹ Ferma coda` (stop cooperativo), `🗑️ Togli` su righe `IN_CODA`, chiarezza stato *Precontrollo pronto — in attesa di conferma* vs *Coda in attesa* + contrasto `Annulla`/`Avvia elaborazione`, barra avanzamento con **% reale pagine/file + cronometro secondi** sulla singola chiamata AI.
   - **2 rifiniture reali emerse da `PLICO_21_27_test_4.pdf`:** pagine di continuazione a **`0` righe** con stesso `fornitore + numero_ddt` ma `tipo`/`data` diversi (`#34/#35` Pancani `26/10254`, `#50/#51` Hilti `258825576`); coerenza `#48` (`22` righe a `0,0 €` → `OK` anziché `DDT CIECO`).
3. **Verifiche esterne ancora aperte per Quality Gate `v0.1.1`:** `TC-02`/`TC-03` (antivirus `.exe`) e `TC-50` (Sync reale Dropbox 2 PC).
4. **Audit & Governance:** valutare `pillow 13.0.0` (`CVE-2026-137940`) + audit profondo del codice + spacchettamento `GEMINI.md` / **Kit Standard Progetti**.

---

## ❓ Decisioni aperte
1. A casa, partiamo subito con **`v0.1.5` (`MIG-14` + pagine `0` righe + coerenza `#48`)** oppure prima con l'**audit `pillow CVE-2026-137940` + spacchettamento `GEMINI.md`**?
2. Vuoi affidare una ricerca/approfondimento notturno (sola lettura, zero modifiche al progetto)?
