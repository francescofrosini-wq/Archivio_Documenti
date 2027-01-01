# Ricevuta di Revisione — Frontend, UI, Accessibilità e Sicurezza client-side

- **Data/ora:** 2027-01-01 22:47 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Gemini Helium (High)`** (soglia minima `High` soddisfatta per revisione UI/frontend; per la parte filtro segreti in `draft_store.js` valutare eventuale contro-verifica `XHigh` se estesa a impostazioni/segreti)
- **Branch / base:** `feat/sync-cifrato` (su commit `2aa82d2`, `APP_VERSION = 0.1.5`, `SCHEMA_VERSION = 6`)
- **Esito:** **`SOSPESA`** *(superata dalla ricevuta di verifica fix [ricevuta_fix_frontend_ui_2027-01-01.md](ricevuta_fix_frontend_ui_2027-01-01.md) dopo correzione dei 14 file frontend; esito originario: 🟡 **CON RISERVE**)*

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `dev/check_frontend_js.py` | `18/18 file superati (sintassi valida, 0 errori)` — **`VERIFICATO`** |
| `pytest tests/test_frontend_form_a11y.py tests/test_file_size_ratchet.py -q` | `12 passed in 1.69s` — **`VERIFICATO`** |
| `pytest -q --ignore=tests/accettazione/test_accettazione_c1_controllo_commit.py` | `434 passed, 1 skipped, 1 warning in 46.64s` — **`VERIFICATO`** |
| `test_accettazione_c1_controllo_commit.py::test_git_rispetta_esito_pre_commit` | Errore MSYS sandbox (`sh.exe: 0xC0000022`) — **`NON VERIFICABILE DA QUI`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | `[OK]` — **`VERIFICATO`** |
| `dev/verifica_moduli.py` | `0 errori, 1 avviso` (`draft_store.js` non assegnato in `dev/moduli_manifest.json`) — **`VERIFICATO`** |
| Verifica integrale su disco di `frontend/` (`HTML`, `CSS`, `18 JS`) | Letti e verificati riga per riga — **`VERIFICATO`** |
| Smoke test visivo browser (`DEV 8766`) con `SHELL_CSP_HEADER` | Non eseguibile senza browser/server esterno — **`NON VERIFICABILE DA QUI`** |

---

## 2. Esito per criteri d'ufficio
- **VERIFICATO:**
  - Assenza di `eval`, `document.write`, `new Function` e `outerHTML` nel codice applicativo JS; uso sistematico di `esc()` per prevenire XSS.
  - Invio di `X-Local-Token` su tutte le chiamate HTTP mutanti in `frontend/js/api.js`.
  - Tutti i campi password sono dentro `<form>` con campo `username` (`autocomplete="username"`).
  - Tutte le spunte sensibili (DPAPI, presa visione perdita chiave, rollback, reset collegamento) partono **disattivate** (*Poka-Yoke* Regola 12).
  - `fatturapaPreviewFrame` usa `sandbox="allow-same-origin allow-modals"` (senza `allow-scripts`).
- **NON VERIFICATO (coperto dai test rossi in [test_accettazione_frontend_ui.py](../../tests/accettazione/test_accettazione_frontend_ui.py)):**
  1. **Modale Versioni privo di CSS:** `openVersionsModal()` in `frontend/js/views/document_detail_view.js:87,104` usa `.modal-overlay` e `.modal-card`, assenti in `frontend/css/layout.css` e `theme.css` (che definiscono `.modal-backdrop` e `.modal-window`).
  2. **`stripSensitiveFields` inerte su stringhe JSON:** `frontend/js/draft_store.js:12-26` non filtra i campi sensibili quando `payload` è una stringa JSON (come `snapshotCurrentForm()`), e `SENSITIVE_KEY_RE` (riga `7`) non copre `chiave`, `recovery`, `codice_recupero`.
  3. **Gestione errori / anti-doppio clic mancante:** mancano `try/catch` o `withBusy` su azioni distruttive e loader in `trash_view.js` (`btnEmptyTrash`, `loadTrashTable`, `data-purge-id`), `rules_templates_view.js` (`loadTemplatesTable`, `data-del-tpl`, `openRuleVersionsPanel`, `loadRulesTable`, `data-del-rule`), `document_detail_view.js` (ripristino in `openVersionsModal`, `btnRestoreXmlOriginal`, `btnDeleteDoc`), `settings_view.js` (`loadLogsTable`), `app.js` (`btnShutdown`).
  4. **Incoerenza `Ctrl+Enter` vs `🔒 Blocca`:** `btnSaveAndLock` (`document_detail_view.js:1103`) chiede conferma su modifiche non salvate, mentre `Ctrl+Enter` (riga `1278`) salva e blocca direttamente; `helpModal` (`frontend/index.html:161`) cita ancora `Salva e chiudi`.
  5. **`toast(msg)` e `showConfirm()`:** `toast()` in `ui_helpers.js:42` ignora il 2° parametro (`"warn"`/`"err"`) passato da `inbox_view.js:395` e `trash_view.js:139,144`; `showConfirm()` (`ui_helpers.js:76-82`) sovrascrive `confirmResolver` se aperto due volte.
  6. **Guardia `beforeunload` residua su `/ingresso`:** dopo uscita confermata da `/ingresso`, `pendingFiles`/`precheckData` restano in memoria e `beforeunload` continua a scattare anche su altre viste.
  7. **Accessibilità reale oltre `id`/`name`:** mancano `<label for>` o `aria-label` su `fSearch`, `fAnno`, `fMese`, `fTipo`, `fStato` (`documents_view.js`), `recAnno`, `recMese` (`reconcile_view.js`), `ptKey..ptInstr` (`<label>` senza `for`) e `mergeSearchInput` (`document_detail_panels.js`), `tplSearchInput` e `rChatMsg` (`rules_templates_view.js`), `sApiKey`, `sSyncFolder`, `logFilterModulo`, `logFilterQuery` (`settings_view.js`), `encUnlockSecret` (`sync_encrypted_templates.js`).
- **NON VERIFICABILE DA QUI:**
  - Smoke test visivo browser su `DEV 8766` (font, PDF.js sotto `SHELL_CSP_HEADER`, console pulita, contrasto Dark/Chiaro dei banner `⛔`/`⚠️`). Nota: in `pdf.min.mjs`/`pdf.worker.min.mjs`, `new Function` compare solo dentro il test `isEvalSupported()` (`try/catch`).
  - Test hook Git MSYS `test_git_rispetta_esito_pre_commit` in sandbox.

---

## 3. Limiti residui dichiarati (fuori dai test automatici di questo giro)
- **Export Excel (`documents_view.js:182` → `backend/api/documents_routes.py:884-900`):** esporta tutti i documenti non `SCARTATO`, inclusi `SQUADRATURA` e `DA_REVISIONARE`, senza filtro né avviso (*decisione aperta con l'utente: escludere oppure solo avvisare con conferma*).
- **Micro-disallineamenti UI in `document_detail_view.js`:** dopo `Salva` senza blocco non si aggiornano `#detailSummaryStrip` / `row-mismatch` / `#detailMotivo`; eliminazione riga (riga `1038`) non rinumera `#` e `name`; scheda *Note* (riga `640`) mostra `s.azione` grezzo invece di `friendlySnapshotAction(s.azione)`.
- **Placeholder & manutenzione:** `frontend/index.html:25` mostra `v0.1.2` fino a `/api/status`; `frontend/js/draft_store.js` manca in `dev/moduli_manifest.json`; 6 file JS superano 400 righe (`document_detail_view.js`: `1322`, `inbox_view.js`: `743`, `settings_view.js`: `593`, `app.js`: `504`, `sync_encrypted_panel.js`: `492`, `rules_templates_view.js`: `419`).

---

## 4. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
2ffd7ccc0997f932  frontend/css/layout.css
df0cc325c6bb0af3  frontend/css/theme.css
53357317b433f50e  frontend/index.html
7bd0f9e4dc462b4b  frontend/js/api.js
c0f54c4e27d55b9e  frontend/js/app.js
8da2db70bd8114ef  frontend/js/draft_store.js
718a8251d9f0b305  frontend/js/formatters.js
b49a737e4b88182a  frontend/js/pdf_viewer.js
a303d79c2f459941  frontend/js/router.js
2de0fabeb202b963  frontend/js/ui_helpers.js
5ce44a8b89fa8cdf  frontend/js/views/document_detail_panels.js
109091978bd8fc02  frontend/js/views/document_detail_view.js
87395e13e1a55c42  frontend/js/views/documents_view.js
7ba4a5d20761e142  frontend/js/views/inbox_view.js
1191ad7b50e701c4  frontend/js/views/reconcile_view.js
d237fbcb4d9085c4  frontend/js/views/rules_templates_view.js
933d6a293401e8b9  frontend/js/views/settings_view.js
a328dcbc69703fd1  frontend/js/views/sync_encrypted_panel.js
935c97d70bfd42c6  frontend/js/views/sync_encrypted_templates.js
3610b85c87e2da21  frontend/js/views/trash_view.js
11f96ebde428ebb4  frontend/js/window_sync.js
0eaa174c4d49c80c  backend/api/documents_routes.py
48f81a9ce9e2bda9  backend/server.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

---

## 5. Via libera
- **Fix consigliato prima del merge su `main` / rilascio:** chiudere i punti coperti da [test_accettazione_frontend_ui.py](../../tests/accettazione/test_accettazione_frontend_ui.py) (senza modificare i test) e decidere come gestire l'export Excel di documenti `SQUADRATURA`/`DA_REVISIONARE`.
- **Modello consigliato per il passo successivo:** **`Gemini Helium (High)`** per implementare i fix in una chat di sviluppo e per la successiva ri-verifica esterna.
