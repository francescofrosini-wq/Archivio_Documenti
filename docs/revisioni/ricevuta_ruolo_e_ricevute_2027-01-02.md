# Ricevuta di Revisione — Ruolo, Garanzia Offline, Ricevute (`DEV-18`), `DEV-17` e blocco push `main`/`master` (`CR-1..CR-7`)

- **Data/ora:** 2027-01-02 08:34 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Gemini Helium (XHigh)`** (soglia `XHigh` soddisfatta per hook, sicurezza, ricevute e governance)
- **Branch / base:** `feat/sync-cifrato` (modifiche locali su commit `9ab85ca`)
- **Sostituisce:** `ricevuta_G2b_lucchetti_2027-01-01.md`, `ricevuta_G3_governance_2027-01-01.md`, `ricevuta_R1_micro_postazione_2027-01-01.md`, `ricevuta_F2_kit_postazione_e_C1_2027-01-01.md` (tutte marcate `SOSPESA`)
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_impronta_e_lettore_2027-01-02.md` per modifica di `dev/verifica_ricevuta.py`; gli altri 10 file restano invariati e ricoperti dalla nuova ricevuta)*

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `tests/accettazione/test_accettazione_ruolo_e_ricevute.py` + `test_accettazione_ruolo_e_ricevute_fix.py` | **`64 passed in 52.01s`** (`52 + 12`) — **`VERIFICATO`** |
| `pytest -q --ignore=tests/accettazione/test_accettazione_c1_controllo_commit.py` | **`505 passed, 1 skipped, 1 warning in 100.30s`** (`K3g` skippato: permesso symlink Windows) — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/controllo_segreti.py` | `[OK]` nessun segreto o file aziendale sensibile — **`VERIFICATO`** |
| Integrità test del revisore (mai modificati dallo sviluppo) | `FB52CAA202D23F70` (`368` righe), `FB9CE096F4103563` (`214` righe) — **`VERIFICATO`** |
| Ratchet dimensioni nuovi/modificati | `verifica_ricevuta.py` `395/400`, `commit_guard.py` `256`, `controllo_commit.py` `145`, `hook_pre_tool_use.py` `183`, `carta_del_ruolo.md` `30`, `GLOBAL_GEMINI.md` `47/50` — **`VERIFICATO`** |
| `test_accettazione_c1_controllo_commit.py` (`sh.exe` MSYS) e `check_ambiente.py --verifica` (`~/.gemini/GEMINI.md`) | Limiti noti sandbox (`0xC0000022` / `Errno 13`); da confermare nel pre-commit reale fuori sandbox — **`NON VERIFICABILE DA QUI`** |

## 2. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **CR-1.** `docs/governance/carta_del_ruolo.md` (`30` righe) separa Titolare / Sviluppatore / Revisore Esterno (permessi, divieti, fermate obbligatorie, divieto di auto-certificazione, limiti noti degli hook); richiamata in `GLOBAL_GEMINI.md` (`v2027-01-02.1`, `47/50` righe).
  - **CR-2.** Garanzia di lavoro offline documentata per commit locali sui branch `feat/...`; zero import di rete e zero `pip-audit` in `dev/controllo_commit.py` e `dev/verifica_ricevuta.py`.
  - **CR-3 + Fix F1–F4 (`dev/verifica_ricevuta.py`):** lettura blob staged (`git show :<file>`), normalizzazione `LF`, SHA-256 16 hex case-insensitive, gestione `ATTIVE`/`SOSPESA` (`Sostituisce:` applicato **solo** da ricevute `VERDE`), rimozione testo barrato `~~...~~` e rifiuto `"non verde"`, blocco cancellazione/rinomina su aree critiche, baseline e ricevute `docs/revisioni/`, default `--root` via `git rev-parse --show-toplevel`, unione `HEAD` + staged per `dev/aree_critiche.json` (percorsi specifici di `Archivio_Documenti` fuori dallo script comune).
  - **CR-4 (`DEV-17`).** Sole riduzioni/rimozioni in `files` consentite senza nuova ricevuta; modifiche a `excluded_files`, `excluded_dirs`, `default_limit`, `tests_limit`, rialzi/aggiunte in `files`, rinomine o JSON corrotto bloccati senza ricevuta verde.
  - **CR-5.** `dev/controllo_commit.py` esegue `("test", "ruff", "segreti", "ricevute")` in modalità *fail-closed* offline.
  - **CR-6 + Fix F5 (`.agents/commit_guard.py` + `hook_pre_tool_use.py`).** Blocco `deny` anche con `AUTORIZZO` di `git push` verso `main`/`master` (`--force`/`-f`/`--force-with-lease`, `HEAD:main`, `feat:refs/heads/main`, `+feat:main`, `:main`, `--delete`, `--all`, `--mirror`, `-C<dir>` attaccato, `cd`/`Set-Location <dir>; git push`, `git push origin :`, `-c push.default=matching`, `git push` nudo con `repo_dir=None` o `HEAD` detached). Branch `feat/...` liberi.
  - **CR-7.** `dev/verifica_ricevuta.py` `395` righe ≤ `400`, privo di percorsi cablati di `Archivio_Documenti` e pronto per il riuso in `Kit_Postazione` (insieme a `dev/controllo_commit.py`).
- **NON VERIFICATO:** nessuno sui criteri `CR-1..CR-7`.
- **NON VERIFICABILE DA QUI:** esecuzione reale del hook `sh.exe` e di `check_ambiente.py --verifica` fuori sandbox; riallineamento di `Kit_Postazione` e `~/.gemini/GEMINI.md` su `CASA` e `UFFICIO`.

## 3. Limiti residui dichiarati
- `dev/verifica_ricevuta.py` ha solo **`5` righe di margine** (`395/400`): al prossimo intervento estrarre un modulo prima di aggiungere logica.
- `verifica_ricevuta.py --tutti` resta rosso sulle ricevute storiche anteriori non sostituite (hash CRLF legacy / file modificati successivamente, es. `../archivio_backoffice/.gitignore` in `ricevuta_F1`). Il blocco pre-commit usa `--staged` (controlla solo i file del commit corrente).
- Gli hook `.agents/` restano una rete di sicurezza locale (*fail-open* se interprete/hook fallisce); le impronte SHA-256 attestano *coerenza* e non sostituiscono *branch protection* lato GitHub né firma crittografica/legale di paternità.
- Le parti di `ricevuta_F2` relative a `Kit_Postazione` (non toccate in questo repo) restano invariate fino al prossimo allineamento di `Kit_Postazione`.

## 4. Impronte dei file revisionati (SHA-256 LF, primi 16 caratteri)
```text
66BEC1E65B8E7755  .agents/commit_guard.py
99EBADAFC46602AC  .agents/hook_pre_tool_use.py
7B685ED99D901D12  dev/controllo_commit.py
5754B2FA16034B22  dev/verifica_ricevuta.py
3915F3714AA6F98A  dev/aree_critiche.json
4D9B068F98E053FD  docs/governance/carta_del_ruolo.md
B1A63E7EC554B9A6  docs/governance/GLOBAL_GEMINI.md
ADC4B14DF9B41ADF  docs/governance/regole_sviluppo_standard.md
6D99C64449E3B0F1  tests/test_hooks_lucchetti.py
FB52CAA202D23F70  tests/accettazione/test_accettazione_ruolo_e_ricevute.py
FB9CE096F4103563  tests/accettazione/test_accettazione_ruolo_e_ricevute_fix.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 5. Via libera
- ✅ **Commit + push su `feat/sync-cifrato` ammesso** (dopo `AUTORIZZO` nella chat di lavoro), includendo gli 11 file sopra, questa ricevuta e le 4 ricevute marcate `SOSPESA` (`G2b`, `G3`, `R1`, `F2`). Subito dopo il push, aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarla con un proprio `commit + push`.
- **Azioni post-commit:** (1) sincronizzare `docs/governance/GLOBAL_GEMINI.md` **`v2027-01-02.1`** in `~/.gemini/GEMINI.md` su `CASA` e `UFFICIO` (`dev/sincronizza_regole.py` simulazione → `.bak` → `--write` + `check_ambiente.py --verifica`); (2) quando si aggiorna `Kit_Postazione`, copiare **`dev/verifica_ricevuta.py` insieme a `dev/controllo_commit.py`** (e `carta_del_ruolo.md`).
- Modello consigliato per il passo successivo: **`Gemini Helium (High)`** per `commit + push` / aggiornamento `STATO_CORRENTE.md` e ripresa della tappa prodotto **`T1a-v0.1.1`**.
