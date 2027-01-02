# Ricevuta di Revisione — Fix Frontend, UI, Accessibilità e `draft_store.js`

- **Data/ora:** 2027-01-01 22:57 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Gemini Helium (High)`** (soglia minima `High` soddisfatta)
- **Branch / base:** `feat/sync-cifrato` (modifiche in working tree su commit `2aa82d2`, `APP_VERSION = 0.1.5`, `SCHEMA_VERSION = 6`)
- **Sostituisce:** [ricevuta_frontend_ui_2027-01-01.md](ricevuta_frontend_ui_2027-01-01.md) (marcata `SOSPESA`)
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_riallineamento_impronte_2027-01-02.md`: solo riallineamento impronte al formato LF, contenuto dei file invariato; esito originario: lotto fix Frontend/UI, accessibilità e `draft_store.js`, 7/7 test di accettazione superati)*

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest tests/accettazione/test_accettazione_frontend_ui.py tests/test_frontend_form_a11y.py tests/test_file_size_ratchet.py -q` | `19 passed in 1.78s` (impronta test accettazione `f3ed74d194f7ebae`, intatta) — **`VERIFICATO`** |
| `pytest -q --ignore=tests/accettazione/test_accettazione_c1_controllo_commit.py` | `441 passed, 1 skipped, 1 warning in 46.40s` (`+7` rispetto ai `434` precedenti) — **`VERIFICATO`** |
| `dev/check_frontend_js.py` | `18/18 file superati (sintassi valida, 0 errori)` — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | `[OK]` (nessun segreto o dato aziendale rilevato) — **`VERIFICATO`** |
| Diff completo dei 14 file modificati | Letto e controllato (`147` inserimenti, `153` rimozioni) — **`VERIFICATO`** |
| Smoke test visivo browser (`DEV 8766`) con `SHELL_CSP_HEADER` | Non eseguibile in sandbox — **`NON VERIFICABILE DA QUI`** |
| `test_accettazione_c1_controllo_commit.py::test_git_rispetta_esito_pre_commit` | Errore MSYS sandbox (`sh.exe: 0xC0000022`) — **`NON VERIFICABILE DA QUI`** |

---

## 2. Esito per criteri d'ufficio
- **`VERIFICATO`:**
  1. **Modale Versioni (`document_detail_view.js`):** convertito a `.modal-backdrop.open` + `.modal-window.modal-sm` + `.modal-header` + `.modal-body` (classi definite in `frontend/css/layout.css`).
  2. **`draft_store.js`:** `stripSensitiveFields()` analizza e ripulisce ricorsivamente anche le stringhe JSON (`{`/`[`) e `SENSITIVE_KEY_RE` include `chiave`, `recovery`, `codice_recupero`. Verificato realmente in Node.js.
  3. **Gestione errori / anti-doppio clic:** `withBusy` o `try/catch` applicati a tutti i 13 handler distruttivi e loader tabella in `trash_view.js`, `rules_templates_view.js`, `document_detail_view.js`, `settings_view.js` e `app.js`.
  4. **`Ctrl+Enter` e `helpModal`:** `Ctrl+Enter` delega ora al click di `#btnSaveAndLock` (stessa conferma su modifiche non salvate); `frontend/index.html` aggiornato a `🔒 Blocca`.
  5. **`toast(msg, level)` e `showConfirm()`:** `toast()` supporta `"ok"`/`"warn"`/`"err"`/`"info"` con stili `.toast-*` in `theme.css`; `showConfirm()` risolve con `false` l'eventuale `confirmResolver` precedente prima di aprirne uno nuovo.
  6. **`beforeunload` su `/ingresso` (`inbox_view.js`):** limitato a `window.location.pathname === "/ingresso"` con reset di `pendingFiles`, `precheckData` e `poorPageDecisions` all'uscita confermata.
  7. **Accessibilità controlli:** aggiunti `<label for>` o `aria-label` espliciti su tutti i 22 controlli censiti (`documents_view.js`, `reconcile_view.js`, `document_detail_panels.js`, `rules_templates_view.js`, `settings_view.js`, `sync_encrypted_templates.js`).
- **`NON VERIFICABILE DA QUI`:** smoke test visivo su Chrome/Edge (`DEV 8766`, PDF.js sotto `SHELL_CSP_HEADER`, contrasto Dark/Chiaro) e test hook Git MSYS in sandbox.

---

## 3. Limiti residui dichiarati
- **Export Excel (`documents_view.js:182` → `backend/api/documents_routes.py:884-900`):** resta da decidere con l'utente se avvisare con conferma oppure escludere automaticamente i documenti `SQUADRATURA`/`DA_REVISIONARE`.
- **Micro-disallineamenti minori invariati:** in `document_detail_view.js` dopo `Salva` senza blocco non si aggiornano `#detailSummaryStrip` / `row-mismatch` / `#detailMotivo`, l'eliminazione riga non rinumera `#` e `name`, la scheda *Note* mostra `s.azione` grezzo; placeholder `v0.1.2` in `frontend/index.html:25`; `draft_store.js` non assegnato in `dev/moduli_manifest.json`; 6 file JS sopra 400 righe.
- **Commercializzazione pubblica `v1.0.0`:** resta bloccata fino a chiusura punti `14–19`, firma Authenticode e revisione legale umana (vedi [ricevuta_fix_sicurezza_audit_2027-01-01.md](ricevuta_fix_sicurezza_audit_2027-01-01.md)).

---

## 4. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
2ffd7ccc0997f932  frontend/css/layout.css
39517f89f10d4cfa  frontend/css/theme.css
80050b52c5918d7a  frontend/index.html
7bd0f9e4dc462b4b  frontend/js/api.js
9b1a2a50ad3b42bb  frontend/js/app.js
9c56ff2df693180f  frontend/js/draft_store.js
718a8251d9f0b305  frontend/js/formatters.js
b49a737e4b88182a  frontend/js/pdf_viewer.js
a303d79c2f459941  frontend/js/router.js
06893e8f892c5eff  frontend/js/ui_helpers.js
ad3a965abf64101c  frontend/js/views/document_detail_panels.js
a95a39eeb5049e42  frontend/js/views/document_detail_view.js
2edd0a41e2f1f21e  frontend/js/views/documents_view.js
85349e0d45cb90d8  frontend/js/views/inbox_view.js
7c31af7c087b5633  frontend/js/views/reconcile_view.js
f33d7fc7297bd6b7  frontend/js/views/rules_templates_view.js
23a91747f0a8d4a9  frontend/js/views/settings_view.js
a328dcbc69703fd1  frontend/js/views/sync_encrypted_panel.js
55a63310882f28be  frontend/js/views/sync_encrypted_templates.js
b2579ff0d4457d77  frontend/js/views/trash_view.js
11f96ebde428ebb4  frontend/js/window_sync.js
0eaa174c4d49c80c  backend/api/documents_routes.py
48f81a9ce9e2bda9  backend/server.py
f3ed74d194f7ebae  tests/accettazione/test_accettazione_frontend_ui.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

---

## 5. Via libera
- **Commit del lotto fix Frontend/UI su `feat/sync-cifrato`:** **VIA LIBERA** (con pre-commit reale attivo fuori sandbox, che verificherà anche `test_git_rispetta_esito_pre_commit`).
- **Modello consigliato per il passo successivo:** **`Gemini Helium (High)`** per `commit + push` e aggiornamento `STATO_CORRENTE.md` nella chat di sviluppo (e per la prosecuzione dei blocchi prodotto).
