# Ricevuta di Revisione — Dominio, Contabilità, Pipeline AI e Migrazioni DB

- **Data/ora:** 2027-01-01 22:22 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Gemini Helium (XHigh)`** (soglia minima `XHigh` soddisfatta per migrazioni DB e regole inviolabili)
- **Branch / base:** `feat/sync-cifrato` (su commit `955eb52`, `APP_VERSION = 0.1.5`, `SCHEMA_VERSION = 6`)
- **Esito:** **`SOSPESA`** *(superata dalla ricevuta finale verde [ricevuta_fix_dominio_pipeline_db_2027-01-01.md](ricevuta_fix_dominio_pipeline_db_2027-01-01.md) dopo i fix sui rilievi 1–10; esito originario: 🔴 **ROSSO**)*

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa prima dei nuovi test) | `454 passed, 1 skipped, 1 warning`, `1 failed` (`test_git_rispetta_esito_pre_commit`: errore MSYS sandbox `sh.exe: 0xC0000022`) — **`VERIFICATO`** (suite) / **`NON VERIFICABILE DA QUI`** (test MSYS in sandbox) |
| `pytest tests/accettazione/test_accettazione_dominio_pipeline_db.py -q` | `12 failed in 2.16s` (tutti i 12 test rossi confermano i rilievi 1–10) — **`VERIFICATO`** |
| `ruff check .` (suite preesistente) | `All checks passed!` — **`VERIFICATO`** |
| `ruff check tests/accettazione/test_accettazione_dominio_pipeline_db.py` | `All checks passed!` — **`VERIFICATO`** |
| `pytest tests/test_file_size_ratchet.py -q` | `10 passed` (nuovo file test: `323` righe ≤ `400`) — **`VERIFICATO`** |
| Verifica integrale su disco dei 23 file nel perimetro | Letti integralmente + riproduzioni sola-lettura — **`VERIFICATO`** |

## 2. Esito per criteri d'ufficio
- **VERIFICATO:**
  - Motore migrazioni (`backend/storage/migrations/runner.py`): backup online SQLite verificato con `PRAGMA integrity_check`, `PRAGMA foreign_key_check` sulle migrazioni rebuild (`3`, `4`, `6`) e `PRAGMA legacy_alter_table = ON` in `m006`.
  - Protezione scansioni e PDF `MISTO` in `backend/pipeline/local_screening.py` (Regola 5) e doppio controllo SHA-256 `.xml`/`.p7m`.
  - Difese immagine (`_MAX_SAFE_IMAGE_PIXELS`, alpha/16-bit/float `NaN`/`Inf`) in `backend/pipeline/scan_quality.py`.
- **NON VERIFICATO (rilievi coperti da `tests/accettazione/test_accettazione_dominio_pipeline_db.py`):**
  1. **Alta — Sconti negativi o con spazio (Regola 1):** `backend/domain/accounting.py:70-129` lascia passare `-100`, `-22`, `22 0` in `_sanitize_discounts`; `parse_sconti_cascata("-100")` rimuove `-` e restituisce `0.0` (riga `2 × 50 €` diventa `0.00 €`).
  2. **Alta — `SET_DIVISORE` non standard moltiplica (Regola 1):** `backend/domain/accounting.py:48-51` e `backend/domain/rules_engine.py:275` — `normalize_multiplier_candidate(50.0)` restituisce `50.0` (`1 × 10 €` diventa `500.00 €`).
  3. **Alta — Riconciliazione mescola fornitori e spezza `/`:** `backend/domain/reconciliation.py:27-37` indicizza `ddt_by_num` solo per numero DDT (senza fornitore), splitta `/` (`123/2026` → `123`, `2026`) e filtra solo il mese singolo (perde fatture emesse il mese successivo).
  4. **Alta — Bypass lucchetto su `replace_existing=True`:** `backend/domain/smart_merge.py:179-194` controlla `locked_at` nel ramo Smart Merge normale, ma non quando `replace_existing=True` ricade sul lookup per `ddt_key` senza `target_doc_id`.
  5. **Media — Classificazione `DDT` / `BOLLA_RESO` troppo larga (Regola 4):** `backend/domain/validators.py:59-106` — `normalize_tipo_doc("FATTURA_TRASPORTO")` → `DDT`, `"RESOCONTO"` → `BOLLA_RESO`, `enforce_no_blind_ddt_classification("DDT", "", "", False)` → `('DDT', None)`, `has_transport_references("Codice articolo ADDT99 pezzo")` → `True` (e matcha anche `"Rif. DDT"` dentro una fattura).
  6. **Media — Confronto `ORIGINALE_XML` cieco su unità di misura e IVA:** `backend/storage/database.py:568-588` legge `r.get("um")` anziché `unita_misura` (`PZ` vs `MT` risultano uguali) e omette `aliquota_iva`, `importo_dichiarato`, `importo_calcolato`, `prezzo_netto`.
  7. **Media — Collisione `ddt_key` vuoto e I/O dentro transazione DB:** `backend/domain/smart_merge.py:144-229` fonde due scansioni dello stesso fornitore prive di `numero_ddt`; `merge_pdf_files()` e `add_log()` sono eseguiti dentro `with get_conn() as conn:`.
  8. **Media — `force_send_filtered_job` senza guardia di stato e opzioni rerun perse:** `backend/pipeline/job_queue.py:305` non vincola `status = 'SCARTATO_LOCALE'`; `backend/api/upload_routes.py:641-654` salva `_WORKER_RERUN_OPTS` ma `_run()` riusa le opzioni del primo lotto.
  9. **Media — Validazione mancante su `PUT /api/rules/{id}` e reset DB non bloccato:** `backend/api/rules_routes.py:65` + `backend/domain/rules_engine.py:114` accettano payload non validati (niente check su `ambito`/`azione_tipo`/`pattern_match`, `updated_by_device`, collisione `rule_hash`); `backend/api/settings_routes.py:415` azzera il DB anche con worker coda attivo.
  10. **Media — `add-alias` può promuovere a `OK` un `DDT CIECO` o vuoto:** `backend/api/settings_routes.py:248` non controlla `ddt_cieco` né `righe == 0`.
- **NON VERIFICABILE DA QUI:** test hook Git MSYS `test_git_rispetta_esito_pre_commit` in sandbox (`0xC0000022`); chiamate API live Google Gemini (non eseguite in audit).

## 3. Limiti residui dichiarati (bassa gravità, non bloccati da test rossi)
- `backend/pipeline/pdf_splitter.py:89`: ramo `SKIP_TO_REVIEW` salta il check duplicati SHA-256 (`seen` / DB).
- `backend/pipeline/template_selector.py:99,121`: match sottostringa su token di 3 caratteri (`ABB`, `TEC`, `ELM` possono generare falsi positivi).
- `backend/domain/accounting.py` e `backend/pipeline/prompts.py`: assenza guardie `math.isfinite()` su `NaN`/`Inf` e uso di `round()` bancario in alcuni confronti interni; ambiguità stringhe italiane tipo `"1.234"` senza decimali.
- `backend/storage/migrations/m006_v013_ddt_key_partial_unique.py:29`: `.replace(...)` case-sensitive fragile se un vecchio DB avesse spazi/case diversi in `CREATE TABLE`.
- `backend/pipeline/job_queue.py:366`: file in staging dei job scartati mai ripuliti automaticamente; `backend/api/upload_routes.py:1253`: `api_upload_single` non supporta ZIP né chunking grandi plichi.
- `backend/domain/reconciliation.py`: filtro mese singolo (non abbina fatture emesse nei primi giorni del mese successivo).
- Restano aperti dalla ricevuta sicurezza precedente (`ricevuta_fix_sicurezza_audit_2027-01-01.md`): punto `6` (`X-Local-Token`), punti `8–13` e punti `14–19` (commercializzazione `v1.0.0`).

## 4. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
6231cc0be5f4b7f6  backend/domain/accounting.py
56cbd90604842a6e  backend/domain/reconciliation.py
ff8f06a1008e903f  backend/domain/rules_engine.py
20f04e5c5de761db  backend/domain/smart_merge.py
f51479c74bf1cf57  backend/domain/validators.py
b880d8d6b974f8c7  backend/pipeline/gemini_client.py
3ab922f1834ecebd  backend/pipeline/job_queue.py
bb367efe44e8d3b6  backend/pipeline/local_screening.py
c56dff9b58a031ca  backend/pipeline/pdf_splitter.py
f95bc3c3534219d0  backend/pipeline/prompts.py
7bcf4f69de96850e  backend/pipeline/scan_quality.py
2c0df57a9bd51123  backend/pipeline/template_selector.py
f06239e98e81f13e  backend/storage/database.py
ca93b5190acf6b1f  backend/storage/migrations/runner.py
618280bd7feaa668  backend/storage/migrations/m001_initial_schema.py
1ab104ed34bc3233  backend/storage/migrations/m002_job_queue.py
fa42dc915e8a5056  backend/storage/migrations/m003_v011_schema.py
2ab561306a97eebe  backend/storage/migrations/m004_fix_regole_versioni_fk.py
68e739e9a8d0a8e7  backend/storage/migrations/m005_v012_schema.py
00e59bcdd0d614fd  backend/storage/migrations/m006_v013_ddt_key_partial_unique.py
fa9994ca43efaf5f  backend/api/upload_routes.py
ba238a0f85e92580  backend/api/rules_routes.py
9e527985604013a6  backend/api/settings_routes.py
297fe9d3350338f9  tests/accettazione/test_accettazione_dominio_pipeline_db.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 5. Via libera
- **Fix in chat di sviluppo:** autorizzato a procedere sui rilievi `1–10` rendendo verdi tutti i test di [test_accettazione_dominio_pipeline_db.py](../../tests/accettazione/test_accettazione_dominio_pipeline_db.py) **senza modificarli** (mantenendo verdi tutti i test esistenti).
- **Merge / rilascio:** bloccato fino a nuova verifica del revisore esterno con ricevuta **`VERDE`** e impronte aggiornate.
- **Modello consigliato per il passo successivo:** **`Gemini Helium (High)`** per implementare i fix in chat di sviluppo; **`Gemini Helium (XHigh)`** per la ri-verifica finale del revisore.
