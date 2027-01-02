# Ricevuta di Revisione — Riallineamento hash SHA-256 al formato LF (4 ricevute del 2027-01-01)

- **Data/ora:** 2027-01-02 08:58 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Claude Opus (High)`** (controllo di uguaglianza byte, nessun nuovo audit di merito: soglia `High` sufficiente)
- **Branch / base:** `feat/sync-cifrato` (su commit `581cc00`, working tree pulito sui file elencati)
- **Sostituisce:** `ricevuta_F1_fetta1_postazione_2027-01-01.md`, `ricevuta_fix_dominio_pipeline_db_2027-01-01.md`, `ricevuta_fix_frontend_ui_2027-01-01.md`, `ricevuta_fix_sicurezza_audit_2027-01-01.md`
- **Esito:** 🟢 **VERDE** *(solo riallineamento del formato delle impronte; contenuto dei file identico a quello revisionato il 2027-01-01)*

---

## 1. Perché questa ricevuta
- Le 4 ricevute del 2027-01-01 calcolavano le impronte sui **byte su disco** (fine riga Windows `CRLF`, come dichiarato in `ricevuta_F1`: "fine riga locali").
- Dal commit `653d619` `dev/verifica_ricevuta.py` calcola le impronte sul **blob Git normalizzato `LF`**. Risultato: `verifica_ricevuta.py --tutti` rifiutava **51 file** pur con contenuto invariato, e avrebbe bloccato ogni futuro commit su quei file.
- Questa ricevuta riscrive le impronte nel formato `LF` **senza rivalutare il merito**: le conclusioni tecniche, i criteri e i limiti restano quelli delle 4 ricevute originali, che restano consultabili (marcate `SOSPESA`, non cancellate).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| Uguaglianza contenuto: per ciascuno dei **63 file** l'impronta originale coincide con i byte su disco o con la versione `CRLF` del contenuto attuale | **63/63 coincidono**, **0 file cambiati** — **`VERIFICATO`** |
| Contenuto su disco = blob nell'indice Git (normalizzato `LF`) per tutti i 63 file | **63/63 uguali** — **`VERIFICATO`** |
| `pytest -q` (suite completa, sandbox) | `1 failed, 537 passed, 1 skipped, 1 warning in 101.66s`; unico errore il noto `test_git_rispetta_esito_pre_commit` (`sh.exe` `0xC0000022` in sandbox) — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `../Archivio_BackOffice/.gitignore` (in `ricevuta_F1`) | Fuori da questo repository: non verificabile da `verifica_ricevuta.py`, escluso dalle impronte — **`NON VERIFICABILE DA QUI`** |
| `test_git_rispetta_esito_pre_commit` fuori sandbox | Da confermare nel pre-commit reale — **`NON VERIFICABILE DA QUI`** |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:** i 63 file coperti dalle 4 ricevute originali sono identici (a meno del fine riga) a quelli revisionati; le impronte sotto sono calcolate come le calcola `dev/verifica_ricevuta.py` (SHA-256 del contenuto normalizzato `LF`, primi 16 caratteri).
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** `../Archivio_BackOffice/.gitignore` (repository esterno); hook `sh.exe` fuori sandbox.

## 4. Limiti residui dichiarati
- Restano validi **tutti** i limiti delle ricevute originali, in particolare: commercializzazione pubblica `v1.0.0` 🔴 **ROSSO** (punti `14–19`, firma Authenticode, revisione legale umana) da `ricevuta_fix_sicurezza_audit` e `ricevuta_fix_dominio_pipeline_db`; export Excel e micro-disallineamenti UI da `ricevuta_fix_frontend_ui`; margine righe di `dev/check_ambiente.py` da `ricevuta_F1`.
- Questa ricevuta **non** è un nuovo audit di sicurezza o migrazioni: se uno dei file elencati cambia, serve una revisione di merito al livello previsto (`XHigh` per sicurezza, crittografia e migrazioni).
- Prevenzione: in corso la proposta (criteri `I1–I7`) di un comando `verifica_ricevuta.py --impronta` e dell'aggiornamento di `template_ricevuta_revisione.md`, per calcolare sempre le impronte nel formato corretto.

## 5. Impronte dei file revisionati (SHA-256 LF, primi 16 caratteri)
Ordine: file da `ricevuta_F1` (5), `ricevuta_fix_dominio_pipeline_db` (25), `ricevuta_fix_frontend_ui` (24), `ricevuta_fix_sicurezza_audit` (9; `documents_routes.py` e `server.py` già elencati). Nessuna riga `#` dentro il blocco: `verifica_ricevuta.py` le interpreta come etichette di repository.
```text
c9f67cb8eca73833  dev/kit_emergenza_pc/02_ricostruisci_progetti.bat
329ff246a848dc68  dev/inizia_sessione.bat
f71517cb864e8823  dev/chiudi_sessione.bat
5dfb6efd362d2729  dev/check_ambiente.py
c77501fb6a0a2436  tests/accettazione/test_accettazione_fetta1_postazione.py
0e298e73383ac8c3  backend/domain/accounting.py
497135b1d878d86d  backend/domain/reconciliation.py
d9af332a4e3fcdb6  backend/domain/rules_engine.py
3a872cffbac975af  backend/domain/smart_merge.py
76710a3e05e3aad4  backend/domain/validators.py
903c15dddd2ac356  backend/pipeline/gemini_client.py
70caa3aeccb64ad3  backend/pipeline/job_queue.py
bb367efe44e8d3b6  backend/pipeline/local_screening.py
d28849892b8cc96a  backend/pipeline/pdf_splitter.py
7979ed1e29b671d4  backend/pipeline/prompts.py
df3cb420c8569e7e  backend/pipeline/scan_quality.py
70c980d37ffe312f  backend/pipeline/template_selector.py
e491747ce0856254  backend/storage/database.py
6f0d265ef1fc26f8  backend/storage/migrations/runner.py
9838b985622d0d81  backend/storage/migrations/m001_initial_schema.py
7a042d4d7ed488af  backend/storage/migrations/m002_job_queue.py
59c3166b44b33957  backend/storage/migrations/m003_v011_schema.py
2ab561306a97eebe  backend/storage/migrations/m004_fix_regole_versioni_fk.py
68e739e9a8d0a8e7  backend/storage/migrations/m005_v012_schema.py
4fde168ea56afdeb  backend/storage/migrations/m006_v013_ddt_key_partial_unique.py
c029258fb0020380  backend/api/upload_routes.py
1179cd87b4971823  backend/api/rules_routes.py
a2aacb3ee14a230e  backend/api/settings_routes.py
ffc7bfa418917e7d  tests/test_v011_level3_guards.py
56b706e0e9c647de  tests/accettazione/test_accettazione_dominio_pipeline_db.py
f9dc8371e5da1ada  frontend/css/layout.css
c88ca312dad913f3  frontend/css/theme.css
64d00811bafdfc3f  frontend/index.html
566533c6ca07a499  frontend/js/api.js
4f555d2899087c9d  frontend/js/app.js
44249af6c1baea5c  frontend/js/draft_store.js
d126dcdb6ee10dc8  frontend/js/formatters.js
a97904aac41338b4  frontend/js/pdf_viewer.js
f923d5dfdb038e62  frontend/js/router.js
5a9001b809d52607  frontend/js/ui_helpers.js
5a46226842868a8d  frontend/js/views/document_detail_panels.js
1dbdd40874a28662  frontend/js/views/document_detail_view.js
be4f052ef0a67104  frontend/js/views/documents_view.js
a754efde774c7809  frontend/js/views/inbox_view.js
d4982ca50e177c5a  frontend/js/views/reconcile_view.js
7d62e867c467952d  frontend/js/views/rules_templates_view.js
b56329c0890d0db1  frontend/js/views/settings_view.js
a328dcbc69703fd1  frontend/js/views/sync_encrypted_panel.js
55a63310882f28be  frontend/js/views/sync_encrypted_templates.js
639e15e1d3d099ff  frontend/js/views/trash_view.js
4587988916431952  frontend/js/window_sync.js
0eaa174c4d49c80c  backend/api/documents_routes.py
4ef36a5e75c630a6  backend/server.py
f3ed74d194f7ebae  tests/accettazione/test_accettazione_frontend_ui.py
11d1ffccf15733a9  backend/api/sync_routes.py
56c219694c440474  backend/ingestion/fatturapa_parser.py
7af44cae5337987c  backend/ingestion/fatturapa_preview.py
05e95182f01e59e8  backend/storage/secrets_dpapi.py
21fc5764a7c63810  installer/build_installer.ps1
698d2e8eb743a20f  installer/setup_venv.bat
beb596ec73c72116  requirements.txt
d76884d5c301bb4e  requirements.lock.txt
1159b252e61efbf2  tests/accettazione/test_accettazione_sicurezza_audit.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push su `feat/sync-cifrato` ammesso** (dopo `AUTORIZZO` nella chat di lavoro) dei soli 5 file di `docs/revisioni/`: questa ricevuta e le 4 ricevute originali marcate `SOSPESA` (solo riga esito modificata). Prima del commit: `python dev/verifica_ricevuta.py --tutti` deve uscire senza righe `[RIFIUTATO]`. Subito dopo il push, aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarla con un proprio `commit + push`.
- Modello consigliato per il passo successivo: **`High`** (commit documentale); per la funzione `--impronta` (criteri `I1–I7`) fermata obbligatoria n. 1 con test del revisore.
