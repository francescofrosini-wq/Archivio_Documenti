# STATO CORRENTE — Archivio Documenti Pro

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per avviare o riprendere una sessione basta scrivere: **`APRI SESSIONE`**. Per preparare la chiusura: **`CHIUDI SESSIONE`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `CASA` *(valore reale `$env:COMPUTERNAME` rilevato il `2027-01-01`)*
- **Branch / Commit:** `feat/sync-cifrato` / `99b43ea` *(pushato su `origin/feat/sync-cifrato`; `Kit_Postazione` `main` / `3f1456d` pushato su `origin/main`; `Archivio_BackOffice` `main` / `5936fb9` pushato su `origin/main`)*
- **Azioni extra fuori Git:** Su `CASA`: `~/.gemini/GEMINI.md` aggiornato a **`v2027-01-01.5`** (backup `.bak`) e pre-commit attivo (`core.hooksPath=.githooks`, `check_ambiente.py --verifica` exit `0`). Su `UFFICIO`: (1) copiare `docs/governance/GLOBAL_GEMINI.md` **`v2027-01-01.5`** in `~/.gemini/GEMINI.md` (con `dev/sincronizza_regole.py` simulazione e `--write`, backup `.bak` e `check_ambiente.py --verifica`); (2) spegnere la **telemetria** (`OFF`); (3) lanciare `python dev/controllo_commit.py --installa` (simulazione) e poi `--installa --write`.

---

## 📍 Dove siamo
- **Aggiornato:** `2027-01-01 23:01` (`CASA` — **Chiuso e pushato lotto fix Frontend/UI, accessibilità e `draft_store.js` con ricevuta verde**)
- **Branch attivo:** `feat/sync-cifrato`
- **Versione app / Schema DB:** `v0.1.5` / `SCHEMA_VERSION = 6` *(tag `v0.1.5` su `79b79b3`)*
- **Quota / Semaforo:** **`🟢 VERDE`** *(rilevazione `2027-01-01 18:57` — Piano `Google AI Ultra`; Gemini: settimanale `99%` [reset `6d 23h`], 5h `99%` [reset `4h 58m`]; Claude/GPT: settimanale `100%`, 5h `100%`; crediti AI: `1708`, overages da verificare manualmente [pallino a destra])*
- **Ambiente & Test (`CASA` `2027-01-01 23:01`):** `pytest -q` (via pre-commit reale su `99b43ea`): **`474 passed, 1 skipped, 1 warning`** (`34.55s`; `K3g` skippato: permesso symlink Windows) · `ruff check .`: **`All checks passed!`** · anti-segreti: **`[OK]`** · `check_frontend_js.py`: **`18/18 [OK]`** · `Kit_Postazione` (`3f1456d`): **`9 passed, 1 skipped`**, `ruff`/`segreti` **`3/3 [OK]`**, `distribuisci_kit.py --dry-run` **`12/12 [OK]`** · `check_ambiente.py`: `Inno Setup 6` rilevato **`6.7.3`** (`1044` righe ≤ `1051`, invariato)
- **Server DEV (`8766`):** **spento**. `PROD` (`8765`) e Sync legacy intatti.
- **Modello consigliato per prossimo blocco:** **`Gemini Helium (High)`** per riprendere le attività prodotto (`MIG-24/25/26`, tappa **`T1a-v0.1.1`** del `2027-01-08`).

---

## ✅ Chiuso / Diagnosi fatta (`2027-01-01` — `CASA`)
- **`97914fc`:** Blocco 3a governance chiuso (`test_file_size_ratchet.py` portabile + `file_size_baseline.json` + promemoria `DEV-17`).
- **`fc2f176`:** Blocco G1 governance chiuso e pushato (`GLOBAL_GEMINI.md` `v2027-01-01.3`, `AGENTS.md`, `piano_b.md`, `flusso_rilascio_e_sessioni.md`, `regole_sviluppo_standard.md`, allineamento `APRI SESSIONE`/`CHIUDI SESSIONE`).
- **`58aeff6` (Blocco G2 lucchetti `.agents/` — pushato su `origin/feat/sync-cifrato`):**
  - Lucchetti automatici in `.agents/` (`hooks.json`, `hook_common.py`, `hook_pre_invocation.py`, `hook_pre_tool_use.py`, `hook_session_start.py`, `shell_guard.py`) per comandi esatti, perimetro revisore fail-closed, soglie modello su audit e controllo mutazioni da terminale (`powershell`, `cmd`, `git`, Python inline via AST).
  - Aggiornati `dev/verifica_audit_subagent.py`, `tests/test_verifica_audit_delegation.py` e `tests/test_hooks_lucchetti.py`.
  - Chiusa revisione G2 con test in `tests/accettazione/test_accettazione_g2_lucchetti.py` e `test_accettazione_g2b_lucchetti.py`, ricevuta verde in `docs/revisioni/ricevuta_G2b_lucchetti_2027-01-01.md` (Claude Opus High) e firma Gemini XHigh.

- **`7d9020b` (Blocco G3 governance — pushato su `origin/feat/sync-cifrato`):**
  - Aggiornati `docs/governance/GLOBAL_GEMINI.md` (`v2027-01-01.4`), `regole_sviluppo_standard.md` (sezione *Lucchetti automatici (`.agents/`)* con i 5 limiti noti e divieti, `STATO_CORRENTE.md` e note `Promemoria:` sotto `AUTORIZZO`), `flusso_rilascio_e_sessioni.md` (ricevuta verde obbligatoria prima di commit/merge sui blocchi sottoposti a revisione, ricevute superate marcate `SOSPESA`).
  - Creato `docs/governance/template_ricevuta_revisione.md`, aggiunto `DEV-18` (`verifica_ricevuta`) in `docs/idee_e_promemoria.md`.
  - Chiusa revisione G3 con `tests/accettazione/test_accettazione_g3_governance.py` (`33 passed`) e ricevuta verde in `docs/revisioni/ricevuta_G3_governance_2027-01-01.md` (Claude Opus High).

- **`35c25ca` (Micro-fix R1 cambio postazione senza sorprese — pushato su `origin/feat/sync-cifrato`):**
  - `dev/inizia_sessione.bat`: `:LOCAL_DIRTY` salta a `:END_ERR` (stop immediato) e `:END_ERR` stampa `[BLOCCO] PC NON PRONTO`.
  - `dev/chiudi_sessione.bat`: controlli `git status --porcelain` e `git log @{u}..HEAD --oneline` con esito `PUOI SPEGNERE` solo se tutto verde, salvato e inviato (altrimenti `NON SPEGNERE` exit `1`); rimossi `--snapshot`/`--aggiorna-lock` e `report_tempi_risorse.py` (resta backup serale Cassaforte).
  - `GLOBAL_GEMINI.md` (`v2027-01-01.5`), `regole_sviluppo_standard.md` (§2.3), `flusso_rilascio_e_sessioni.md`: `STATO_CORRENTE.md` aggiornata (con `AUTORIZZO`) e salvata subito con un proprio `commit + push`; `report_tempi_risorse.py` lanciato dalla chat prima del commit finale.
  - Chiusa revisione R1 con `tests/accettazione/test_accettazione_r1_micro_postazione.py` (`11 passed`) e ricevuta verde in `docs/revisioni/ricevuta_R1_micro_postazione_2027-01-01.md` (Claude Opus High).

- **`9ab9165` (Blocco C1+C1b controllo pre-commit e lucchetti `deny` — pushato su `origin/feat/sync-cifrato`):**
  - Creati `.githooks/pre-commit` (LF, fail-closed), `dev/controllo_commit.py` (`test`, `ruff`, `segreti`, `--installa` `--dry-run`/`--write`) e `.agents/commit_guard.py` (`--no-verify`/`--no-v*`/`-n`, `core.hooksPath`, `remove/rename-section core`, `-EncodedCommand`, `GIT_CONFIG_*`); aggiunto `.githooks/* text eol=lf` in `.gitattributes`.
  - `.agents/hook_pre_tool_use.py`: eliminati tutti i `force_ask` (solo `deny`); `dev/check_ambiente.py` (`1017` ≤ `1051`): `verifica_controllo_commit(root)` e `exit 25` prioritario su `10` (dopo `15` governance). Aggiornati `regole_sviluppo_standard.md` §2.5/§4 e `tests/test_hooks_lucchetti.py`.
  - Chiusa revisione C1+C1b con `test_accettazione_c1_controllo_commit.py` + `test_accettazione_c1b_correzioni.py` (`53 passed` fuori sandbox) e ricevuta verde in `docs/revisioni/ricevuta_C1_controllo_commit_2027-01-01.md` (Gemini Helium XHigh); primo commit reale superato con hook attivo (`413 passed`).
- **`e243ff4` / BackOffice `5936fb9` (Fetta 1 postazione e kit emergenza, F1–F5 — pushati su `origin`):**
  - **F1 (`Archivio_BackOffice` `main`, `5936fb9`):** `origin/main` collegato su GitHub; `cruscotto_officina.html` aggiunto a `.gitignore` e rimosso dal tracciamento Git (`git rm --cached`, file locale conservato su disco).
  - **F2 (`dev/kit_emergenza_pc/02_ricostruisci_progetti.bat`):** include `Archivio_Documenti`, `Archivio_BackOffice` e `Rapportini` su `main` (rimosso `sviluppo-v0`), modalità online e offline invariate.
  - **F3 (`dev/inizia_sessione.bat`, `dev/chiudi_sessione.bat`):** gestione esplicita di `exit 25` (`:ERR_PRECOMMIT` / `:GOV_ERR_PRECOMMIT`) distinta da `exit 15` (`governance`), con causa `pre-commit` non attivo, rimedio `python dev/controllo_commit.py --installa` / `--write` e blocco (`PC NON PRONTO` / `NON SPEGNERE`).
  - **F4 (`dev/check_ambiente.py`, `1044` righe ≤ `1051`):** aggiunto `detect_inno_setup_version()` (fallback locale su `ISCC.exe` + `whatsnew.htm`, Registro prioritario); rilevato `6.7.3` su `CASA` (`7` righe residue di margine).
  - **F5:** script `.bat` verificati senza BOM e con soli fine riga `CRLF`.
  - Chiusa revisione Fetta 1 con `tests/accettazione/test_accettazione_fetta1_postazione.py` (`11 passed`, impronta `C77501FB6A0A2436`) e ricevuta verde in `docs/revisioni/ricevuta_F1_fetta1_postazione_2027-01-01.md` (Gemini Helium High); pre-commit reale superato (`424 passed, 1 warning`).
- **`c161433` / `Kit_Postazione` `3f1456d` (Fetta 2 [K1–K5] + ri-verifica C1 — pushati su `origin`):**
  - **K1/K2 (`C:\Sviluppo\Kit_Postazione`, `main`, `3f1456d`):** creato e pushato su `origin/main` con soli file comuni (`docs/governance/*`, template, `.githooks/pre-commit`, `ruff.toml`, `dev/controllo_commit.py`, `dev/controllo_segreti.py`, `dev/sincronizza_regole.py`, `dev/sincronizza_librerie.py`, `dev/distribuisci_kit.py`, `tests/test_kit_postazione.py`, `.gitattributes`, `.gitignore`, `README.md`). `distribuisci_kit.py --dry-run` verso `Archivio_Documenti`: **`12/12 [OK] Gia' allineato`**; `controllo_commit.py`: **`3/3 [OK]`** (`9 passed, 1 skipped`).
  - **K3 (`dev/sincronizza_regole.py`, `251` righe):** `--sorgente`, `--dest`, `--dry-run` default, `--write`, anti-downgrade `Governance-Version`, rifiuto symlink, `.bak` byte-esatto, scrittura atomica LF e verifica SHA-256 LF.
  - **K4 (`dev/sincronizza_librerie.py`, `321` righe + impronte SHA-256 reali):** `--lock` ripetibile, `--python`, `--verifica-hash`, `--dry-run`/`--write`, protezione `pip`/`setuptools`/`wheel`, `--require-hashes --no-deps`, fail-closed su lock senza hash. Impronte ufficiali PyPI SHA-256 aggiunte a `requirements.lock.txt` (`37` pacchetti, `773` hash) e `dev/requirements-dev.lock.txt` (`35` pacchetti, `435` hash). `dev/check_ambiente.py` invariato (`1044` righe).
  - **Ri-verifica C1 (`dev/controllo_commit.py`, `140` righe + `dev/controllo_segreti.py`, `133` righe):** fallback fail-closed `check_ambiente.py` → `controllo_segreti.py` → `FileNotFoundError`; ricevuta `C1` precedente marcata `SOSPESA`.
  - Chiusa revisione Fetta 2 + C1 con `tests/accettazione/test_accettazione_fetta2_postazione.py` (`88AA8007AFE6BACB`) e ricevuta verde in `docs/revisioni/ricevuta_F2_kit_postazione_e_C1_2027-01-01.md` (Gemini Helium XHigh); pre-commit reale superato (`446 passed, 1 skipped, 1 warning`).
- **`7f8d070` (Fix tecnici audit sicurezza — pushato su `origin/feat/sync-cifrato`):**
  - Chiusi i punti `1–5`, `7`, `11`, deadlock Sync e gestione `.p7m` binario: bollino `.p7m` non verificato (`fatturapa_preview.py`), `SHELL_CSP_HEADER` + `nosniff`/`DENY`/`no-referrer` (`server.py`), `nosniff` su `/api/documents/{id}/pdf` (`documents_routes.py`), lock `_acquire_sync_locks()` su `POST /folder` con `get_sync_enc_summary()` spostato dopo `finally:` su `/folder` e `/init` (`sync_routes.py`), migrazione a `defusedxml.ElementTree` + `defusedxml>=0.7.1` in `requirements.txt` e `defusedxml==0.7.1` con hash SHA-256 in `requirements.lock.txt`, `_maybe_decode_base64_p7m()` senza `.strip()` sui DER binari (`fatturapa_parser.py`), `unprotect_secret()` *fail-closed* (`secrets_dpapi.py`), `setup_venv.bat` e `build_installer.ps1` vincolati a `requirements.lock.txt --require-hashes --no-deps`.
  - Chiusa revisione con `tests/accettazione/test_accettazione_sicurezza_audit.py` (`9 passed`) e ricevuta verde **`XHigh`** in `docs/revisioni/ricevuta_fix_sicurezza_audit_2027-01-01.md` (`ricevuta_audit_sicurezza_conformita_2027-01-01.md` marcata `SOSPESA`). Pre-commit reale superato (`455 passed, 1 skipped, 1 warning`). Commercializzazione pubblica `v1.0.0` ancora bloccata fino a punti `14–19`, firma Authenticode e revisione legale.
- **`9bfd2a4` (Fix dominio, contabilità, pipeline AI e DB [punti 1–10] — pushato su `origin/feat/sync-cifrato`):**
  - Chiusi tutti i 10 rilievi audit: sconti negativi/con spazio (`accounting.py`), `SET_DIVISORE` ristretto a `10/100/1000/10000` e moltiplicatore `<= 1.0` (`accounting.py`, `rules_engine.py`), riconciliazione per fornitore + numero senza spezzare `/` (`reconciliation.py`), controllo `locked_at` su `replace_existing=True` senza `target_doc_id` + `ddt_key=""` se `numero_ddt` vuoto e `merge_pdf_files()`/`add_log()` fuori da `with get_conn()` (`smart_merge.py`), Regola 4 rigorosa su `DDT`/`BOLLA_RESO`/confini di parola (`validators.py`), confronto `ORIGINALE_XML` esteso a `unita_misura`/IVA/importi (`database.py`), guardia `status='SCARTATO_LOCALE'` su `force_send_filtered_job` (`job_queue.py`), opzioni rerun `_WORKER_RERUN_OPTS` applicate nel loop worker (`upload_routes.py`), validazione e collisione `rule_hash` `409` su `PUT /api/rules/{id}` (`rules_engine.py`, `rules_routes.py`), blocco `409` su `POST /api/db/reset` con worker attivo e `add-alias` sicuro su `DDT CIECO`/senza righe (`settings_routes.py`).
  - Allineati 2 test in `tests/test_v011_level3_guards.py` (`evidenza_trasporto="Documento di trasporto"`). Chiusa revisione con `tests/accettazione/test_accettazione_dominio_pipeline_db.py` (`12/12` verdi) e ricevuta verde **`XHigh`** in `docs/revisioni/ricevuta_fix_dominio_pipeline_db_2027-01-01.md` (`ricevuta_dominio_pipeline_db_2027-01-01.md` marcata `SOSPESA`). Pre-commit reale superato (`467 passed, 1 skipped, 1 warning`, `ruff` e anti-segreti `[OK]`). Commercializzazione `v1.0.0` ancora bloccata fino a punti `14–19`, firma Authenticode e revisione legale.
- **`99b43ea` (Fix Frontend/UI, accessibilità e `draft_store.js` — pushato su `origin/feat/sync-cifrato`):**
  - Chiusi i 7 rilievi della revisione UI: modale Versioni migrato a `.modal-backdrop.open`/`.modal-window` (`document_detail_view.js`), filtro segreti su stringhe JSON e chiavi italiane/recovery (`draft_store.js`), `withBusy`/`try/catch` sui 13 handler distruttivi e loader (`trash_view.js`, `rules_templates_view.js`, `document_detail_view.js`, `settings_view.js`, `app.js`), `Ctrl+Enter` delegato a `#btnSaveAndLock` e `helpModal` aggiornato a `Blocca` (`index.html`), `toast(msg, level)` con stili in `theme.css` e `showConfirm()` anti-sovrapposizione (`ui_helpers.js`), `beforeunload` di `/ingresso` limitato alla rotta con reset stato all'uscita (`inbox_view.js`), `<label for>`/`aria-label` espliciti sui 22 controlli mancanti (`documents_view.js`, `reconcile_view.js`, `document_detail_panels.js`, `rules_templates_view.js`, `settings_view.js`, `sync_encrypted_templates.js`).
  - Chiusa revisione con `tests/accettazione/test_accettazione_frontend_ui.py` (`7/7` verdi, ratchet righe rispettato senza toccare `file_size_baseline.json`) e ricevuta verde **`High`** in `docs/revisioni/ricevuta_fix_frontend_ui_2027-01-01.md` (`ricevuta_frontend_ui_2027-01-01.md` marcata `SOSPESA`). Pre-commit reale superato (`474 passed, 1 skipped, 1 warning`, `ruff` e anti-segreti `[OK]`). Resta aperta la decisione utente sull'export Excel dei documenti `SQUADRATURA`/`DA_REVISIONARE`.
- **Decisioni prese (`2027-01-01` — utente):**
  - **Base versioni:** la decide solo l'utente (comando esplicito + `AUTORIZZO`).
  - **Tappa `T1a-v0.1.1`:** spostata dal `2027-01-05` al **`2027-01-08`** in `CRUSCOTTO_GLOBALE.md` e `docs/obiettivi_progetto.json`.
  - **Abbonamento / Privacy:** scelta di **Ultra 5x** e **telemetria `OFF`** (da spegnere anche su `UFFICIO`).
  - **Architettura `Kit_Postazione` e revisore (`2027-01-01 19:54`):** scelto un **4° piccolo repository comune** (es. `C:\Sviluppo\Kit_Postazione`) come sorgente unica di regole, lucchetti, pre-commit e verifica PC; **chat singola per progetto** di default + **`.code-workspace` multi-cartella** solo per modifiche trasversali/contratti (previa estensione di `.agents/hook_common.py` oltre `workspacePaths[0]`).
- **Diagnosi disco multi-progetto (`2027-01-01` — aggiornata dopo Fetta 1):**
  - **`Archivio_BackOffice`:** `origin/main` collegato e pushato (`5936fb9`); `cruscotto_officina.html` ignorato e non tracciato (F1 chiusa); restano: `.venv`/`requirements.txt`/`dev/` assenti (usa `.venv` di `Archivio_Documenti`), `apri_cruscotto.bat` con `if errorlevel 1 (...)` multilinea, `.agents/`, `AGENTS.md`, pre-commit, `tests/accettazione/`, `docs/revisioni/`.
  - **`Rapportini`:** verificato su Git/GitHub (`origin`, branch `dev` e `main`, pulito); restano: `.venv`, `prepara_postazione.bat`, `.agents/`, `AGENTS.md`, pre-commit, `tests/accettazione/`, `docs/revisioni/`; `inizia_sessione.bat` stampa `[OK] PC pronto` anche con file sporchi e `chiudi_sessione.bat` esce `0` anche su errori.

---

## ⏳ Da fare ora
1. **Allineamento locale su `UFFICIO`:** copiare `docs/governance/GLOBAL_GEMINI.md` `v2027-01-01.5` in `~/.gemini/GEMINI.md` (con `dev/sincronizza_regole.py` simulazione e `--write`), spegnere la telemetria (`OFF`) e lanciare `python dev/controllo_commit.py --installa` (simulazione) e poi `--installa --write` (`CASA` già allineato a `exit 0`).
2. **Prossimo blocco prodotto (tappa `T1a-v0.1.1` del `2027-01-08`):** `MIG-24` (Cestino e duplicati ricaricati), `MIG-25` (autosave anti-crash), `MIG-26` (`Salva e blocca` + banner/ripristino snapshot XML), `DEV-15` (sistema informativo verso il cliente).
3. **Manutenzione residua `Kit_Postazione` / postazione:** attivare pre-commit in `Kit_Postazione` (`--installa --write`), rimuovere `filelock 4.7.0` orfano dalla `.venv` (`dev/sincronizza_librerie.py --write`), classificare VEX **`CVE-2026-137940`** (`pillow==13.0.0`, `Fix Versions` vuoto) prima del prossimo rilascio; a seguire estensione `hook_common.py` per `.code-workspace`, allineamento `Archivio_BackOffice`/`Rapportini` e refactoring di `dev/check_ambiente.py` (`1044/1051`).
4. **Fase 2 `MIG-21b`:** menu di selezione modello visualizzazione FatturaPA (default / AssoSoftware / XSL personalizzato in `/impostazioni`).
5. **Prima del rilascio / merge principale:** verifica del revisore esterno (più pre-controllo interno `COM-21`), smoke test visivo UI su `DEV 8766` con nuova `SHELL_CSP_HEADER` (PDF.js/font), `pip-audit` online, decisione su punto `6` (`X-Local-Token`) e chiusura punti `14–19` + firma Authenticode prima di commercializzare `v1.0.0`.

---

## ❓ Decisioni aperte
1. **Manutenzione rapida opzionale:** rimuovere `filelock 4.7.0` orfano dalla `.venv` (`sincronizza_librerie.py --write`), attivare pre-commit in `Kit_Postazione` (`controllo_commit.py --installa --write`) e confermare `.venv` dedicati per `BackOffice`/`Rapportini`.
2. **`MIG-25` (congelato in attesa di risposta):**
   - `settings_view.js`: lista bianca esplicita dei soli campi non sensibili (consigliata) vs regex `SENSITIVE_KEY_RE`?
   - Confermare se includere verifica browser `DEV 8766` di `T25-03` (`Ripristina bozza` + Undo/Redo) e `T25-06` (conflitto `updated_at`) prima di `AUTORIZZO`.
3. **A seguire dopo G1–G3:** decidere se portare `3a` + `G1–G3` su `main` (cherry-pick), poi allineare `Archivio_BackOffice` (`3b`) e `Rapportini` (`3c`).
