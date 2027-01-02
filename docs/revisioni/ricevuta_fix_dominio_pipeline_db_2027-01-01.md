# Ricevuta di Revisione — Fix Dominio, Contabilità, Pipeline AI e DB (punti 1–10)

- **Data/ora:** 2027-01-01 22:37 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Gemini Helium (XHigh)`** (soglia minima `XHigh` soddisfatta per migrazioni DB e regole inviolabili)
- **Branch / base:** `feat/sync-cifrato` (modifiche in working tree su commit `955eb52`, `APP_VERSION = 0.1.5`, `SCHEMA_VERSION = 6`)
- **Sostituisce:** [ricevuta_dominio_pipeline_db_2027-01-01.md](ricevuta_dominio_pipeline_db_2027-01-01.md) (marcata `SOSPESA`)
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_riallineamento_impronte_2027-01-02.md`: solo riallineamento impronte al formato LF, contenuto dei file invariato; esito originario: lotto fix dominio, contabilità, pipeline AI e DB — punti `1–10` · 🔴 **ROSSO** commercializzazione pubblica `v1.0.0`, ancora in attesa di punti `14–19`, firma Authenticode e revisione legale)*

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa) | `466 passed, 1 skipped, 1 warning`, `1 failed` (`test_git_rispetta_esito_pre_commit`: errore MSYS sandbox `sh.exe: 0xC0000022`) — **`VERIFICATO`** (suite) / **`NON VERIFICABILE DA QUI`** (test MSYS in sandbox) |
| `tests/accettazione/test_accettazione_dominio_pipeline_db.py` | `12/12` verdi (impronta `56b706e0e9c647de`, invariata dopo aggiustamento `test_punto3` autorizzato) — **`VERIFICATO`** |
| `tests/test_v011_level3_guards.py` | Diff verificato (aggiunte solo 2 righe `evidenza_trasporto="Documento di trasporto"`), entrambi verdi — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | `[OK]` (nessun segreto o dato aziendale rilevato) — **`VERIFICATO`** |
| Verifica diff completo dei 10 file applicativi | Letto e controllato riga per riga — **`VERIFICATO`** |

## 2. Esito per criteri d'ufficio
- **VERIFICATO:**
  1. **Sconti negativi o con spazio (Regola 1):** `backend/domain/accounting.py` normalizza `sc_abs`, splitta correttamente gli spazi/separatori in `_sanitize_discounts` e blocca `-100`, `-22`, `22 0`.
  2. **`SET_DIVISORE` non standard (Regola 1):** `normalize_multiplier_candidate()` restituisce solo inversi validi o valori `<= 1.0`; `rules_engine.apply_rules_to_text()` accetta solo `10/100/1000/10000`.
  3. **Riconciliazione DDT↔Fatture:** `backend/domain/reconciliation.py` abbina su `(norm_vendor_key(fornitore), _norm_num(numero))` senza spezzare `/`.
  4. **Lucchetto su `replace_existing=True`:** `backend/domain/smart_merge.py` controlla `locked_at` anche sul ramo lookup per `ddt_key` senza `target_doc_id`.
  5. **Classificazione `DDT` / `BOLLA_RESO` (Regola 4 — Opzione A):** `backend/domain/validators.py` valuta `FATTURA` prima di `DDT`, usa regex con confini di parola per `RESO`/`DDT`, esclude `Rif. DDT` e richiede sempre evidenza di trasporto esplicita.
  6. **Confronto `ORIGINALE_XML`:** `backend/storage/database.py` legge `r.get("um") or r.get("unita_misura")` e include `prezzo_netto`, `importo_dichiarato`, `importo_calcolato` e `aliquota_iva`.
  7. **Collisione `ddt_key` vuoto e I/O fuori transazione DB:** `backend/domain/smart_merge.py` lascia `ddt_key = ""` se `numero_ddt` manca ed esegue `merge_pdf_files()` e i log di scrittura fuori da `with get_conn()`.
  8. **`force_send_filtered_job` e rerun worker coda:** `backend/pipeline/job_queue.py` vincola `status = 'SCARTATO_LOCALE'` anche nella `WHERE`; `backend/api/upload_routes.py` legge e applica `_WORKER_RERUN_OPTS` nel loop `_run()`.
  9. **Validazione `PUT /api/rules/{id}` e blocco `POST /api/db/reset`:** `backend/domain/rules_engine.py` + `backend/api/rules_routes.py` validano `pattern_match`, `ambito`, `azione_tipo`, `is_regex`, `SET_DIVISORE`, collisione `rule_hash` (`409`) e `updated_by_device`; `backend/api/settings_routes.py` blocca il reset con `409` se il worker coda è attivo.
  10. **`add-alias` sicuro:** `backend/api/settings_routes.py` non promuove a `OK` un `DDT CIECO` o un `DDT` privo di righe.
  - Confermati anche i presidi già verificati al primo giro (`runner.py` migrazioni/backup online/`foreign_key_check`, protezione scansioni/PDF `MISTO` in `local_screening.py`, difese immagine/NaN in `scan_quality.py`).
- **NON VERIFICABILE DA QUI:** test hook Git MSYS `test_git_rispetta_esito_pre_commit` in sandbox (`0xC0000022`, verificato dal pre-commit reale fuori sandbox); chiamate API live Google Gemini.

## 3. Limiti residui dichiarati
- **Bassa gravità (invariati dal giro precedente):** `pdf_splitter.py:89` (ramo `SKIP_TO_REVIEW` salta dedup SHA-256), `template_selector.py:99,121` (sottostringhe da 3 caratteri), `math.isfinite()` / `round()` in `accounting.py` e `prompts.py`, `.replace(...)` case-sensitive in `m006_v013_ddt_key_partial_unique.py:29`, staging scartati mai ripuliti (`job_queue.py:366`), `api_upload_single` senza ZIP/chunking (`upload_routes.py:1253`), finestra mese singolo in `reconciliation.py`, validazione `SET_DIVISORE`/`is_regex` non replicata in `rules_engine.create_rule` (mitigata da `apply_rules_to_text`).
- **Sicurezza / commercializzazione (aperti dalla ricevuta precedente):** punto `6` (`X-Local-Token`), punti `8–13` e punti `14–19` + firma Authenticode + revisione legale umana.

## 4. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
0a4727b8c97fc463  backend/domain/accounting.py
6013bb79e3158234  backend/domain/reconciliation.py
46b0ee6599491f68  backend/domain/rules_engine.py
5db9a446570c8aed  backend/domain/smart_merge.py
493c1ef0fbe93dff  backend/domain/validators.py
b880d8d6b974f8c7  backend/pipeline/gemini_client.py
70caa3aeccb64ad3  backend/pipeline/job_queue.py
bb367efe44e8d3b6  backend/pipeline/local_screening.py
c56dff9b58a031ca  backend/pipeline/pdf_splitter.py
f95bc3c3534219d0  backend/pipeline/prompts.py
7bcf4f69de96850e  backend/pipeline/scan_quality.py
2c0df57a9bd51123  backend/pipeline/template_selector.py
e491747ce0856254  backend/storage/database.py
ca93b5190acf6b1f  backend/storage/migrations/runner.py
618280bd7feaa668  backend/storage/migrations/m001_initial_schema.py
1ab104ed34bc3233  backend/storage/migrations/m002_job_queue.py
fa42dc915e8a5056  backend/storage/migrations/m003_v011_schema.py
2ab561306a97eebe  backend/storage/migrations/m004_fix_regole_versioni_fk.py
68e739e9a8d0a8e7  backend/storage/migrations/m005_v012_schema.py
00e59bcdd0d614fd  backend/storage/migrations/m006_v013_ddt_key_partial_unique.py
c029258fb0020380  backend/api/upload_routes.py
1ee9a75c5997972b  backend/api/rules_routes.py
93fd62305e4986b3  backend/api/settings_routes.py
24e6f1e9ef25049c  tests/test_v011_level3_guards.py
56b706e0e9c647de  tests/accettazione/test_accettazione_dominio_pipeline_db.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 5. Via libera
- **Commit del lotto fix su `feat/sync-cifrato`:** **VIA LIBERA** (con hook pre-commit attivo fuori sandbox, che verificherà anche `test_git_rispetta_esito_pre_commit`).
- **Commercializzazione pubblica (`v1.0.0`):** resta **BLOCCATA** fino a chiusura punti `14–19`, firma Authenticode e revisione legale umana.
- **Modello consigliato per il passo successivo:** **`Gemini Helium (High)`** per `commit + push` (e aggiornamento `STATO_CORRENTE.md` in chat di sviluppo) e per l'eventuale **revisione #2 (Frontend/UI)** in nuova chat.
