# Ricevuta di Revisione — Blocco C1 + C1b (controllo automatico pre-commit e lucchetti `deny`)

- **Data/ora:** 2027-01-01 19:39
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **Gemini Helium (XHigh)** *(test base C1 scritti da precedente sessione `RUOLO REVISORE` Claude Opus 5.5 High; test integrativi C1b e verifica finale eseguiti da Gemini Helium XHigh)*
- **Branch / base:** `feat/sync-cifrato`, modifiche locali non committate sopra `b86d211`
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-01 21:36: impronta `dev/controllo_commit.py` variata da `3766E19B1FCD412A` a `BF22B5055FE0378D`; ri-verificata in `docs/revisioni/ricevuta_F2_kit_postazione_e_C1_2027-01-01.md`)*

---

## 1. Flusso seguito
1. Prima verifica su C1 (già implementato sopra `b86d211`): `33/33` verdi su C1 fuori sandbox (`sh.exe` bloccato solo dentro sandbox Windows da `0xC0000022`), ma individuato 1 bug reale in `dev/check_ambiente.py` (`exit 10` anziché `25` con programmi indietro e pre-commit mancante) e 2 lacune residue in `.agents/commit_guard.py` (`--no-v*`, `rename-section core`, `-EncodedCommand` fail-closed, `GIT_CONFIG_*`).
2. Decisione utente (`1`, 2027-01-01 19:32): correzione immediata prima del commit.
3. Nuovi test rossi del revisore in `tests/accettazione/test_accettazione_c1b_correzioni.py` (impronta `5062AB5E49347D03`): primo giro `14 failed, 6 passed` (rossi solo bug e bypass, verdi tutti i controlli di non-regressione).
4. Correzioni applicate nella chat di lavoro senza toccare `tests/accettazione/`.
5. Verifica finale su disco (questa ricevuta).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa, in sandbox) | `1 failed, 412 passed, 1 warning in 42.68s` — unico errore `sh.exe` `0xC0000022` in sandbox su `test_git_rispetta_esito_pre_commit[...-True]` |
| `tests/accettazione/` C1 + C1b (fuori sandbox) | `53 passed in 1.27s` (inclusi i 3 casi end-to-end Git `exit 0`, `exit 1`, script mancante) — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | `exit 0` (`[OK]`) — **`VERIFICATO`** |
| Ratchet righe (`tests/test_file_size_ratchet.py`) | incluso in `pytest -q` verde (`dev/check_ambiente.py`: `1017` ≤ baseline `1051`; `.agents/commit_guard.py`: `123`; `dev/controllo_commit.py`: `132`) — **`VERIFICATO`** |
| `.githooks/pre-commit` e `core.hooksPath` | `995` byte, LF (zero CRLF), inizia con `#!/bin/sh`, `core.hooksPath=.githooks` attivo sul PC — **`VERIFICATO`** |
| Integrità test del revisore | `test_accettazione_c1b_correzioni.py` = `5062AB5E49347D03` (identico alla stesura); `test_accettazione_c1_controllo_commit.py` = `5A75B2F35577E780` (327 righe) — **`VERIFICATO`** |
| `dev/check_ambiente.py --verifica` (`~/.gemini/GEMINI.md`, `Inno Setup 6`) | sandbox `Errno 13` su `GEMINI.md` e `Inno Setup 6` non rilevato (`exit 15`); pre-commit stampato `[OK]` — **`NON VERIFICABILE DA QUI`** |
| Commit reale end-to-end su *questo* repository completo | non eseguito (perimetro revisore: zero mutazioni Git) — **`NON VERIFICABILE DA QUI`** |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **C1–C3.** `.githooks/pre-commit` (LF, `#!/bin/sh`) richiama `dev/controllo_commit.py` (`test`, `ruff`, `segreti`), propaga l'errore ed è fail-closed se lo script manca o fallisce; nessuna variabile di bypass nei due file.
  - **C4.** Le chat AI non possono aggirare il pre-commit nemmeno con `AUTORIZZO`: `--no-verify`, `-n`, `-nm`, `--no-v`/`--no-ver`/`--no-verif` (commit e push), `-c core.hooksPath=...`, `git config` su `core.hooksPath`, `remove-section`/`rename-section` su `core`, `powershell`/`pwsh -EncodedCommand` (fail-closed) e `GIT_CONFIG_PARAMETERS` / `GIT_CONFIG_COUNT` / `GIT_CONFIG_KEY_*`.
  - **C5.** Nessun `force_ask` / `ask` nei lucchetti `.agents/*.py`; senza `AUTORIZZO` o con registro chat illeggibile il lucchetto risponde `deny`.
  - **C6.** `dev/controllo_commit.py --installa` gira in `--dry-run` di default e scrive solo con `--write`; `dev/check_ambiente.py` (`verifica_controllo_commit`) lo verifica in `--verifica`.
  - **C1b-1.** Con `outdated` non vuoto, `gov_ok=True` e `commit_ok=False`, `cmd_verify` restituisce **`25`** (blocco) invece di `10`, sia non interattivo sia rispondendo `n`; resta `15` prioritario per governance e `10` se il pre-commit è attivo.
  - **C1b-3.** Nessun falso positivo su `--no-verify`/`--no-v` nel messaggio di commit, `-v`/`--verbose`, o `--rename-section branch.old branch.new`.
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** esecuzione completa di `check_ambiente.py --verifica` fuori sandbox (`~/.gemini/GEMINI.md`, `Inno Setup 6`); esecuzione del primo commit reale su questo repository con l'hook completo.

## 4. Limiti residui dichiarati
- In `dev/inizia_sessione.bat` e `dev/chiudi_sessione.bat`, il codice `25` blocca correttamente ma mostra ancora un messaggio generico (`codice di errore inatteso: 25` / `[BLOCCO GOVERNANCE]`): migliorabile in linguaggio da ufficio nel futuro kit postazione.
- In `dev/check_ambiente.py`, alcune liste di costanti non correlate al blocco restano compattate su righe lunghe (`1017` righe ≤ baseline `1051`): preferibile estrarre un modulo separato al prossimo intervento sul file.
- Varianti indirette fuori dal perimetro del parser terminale (es. `New-Item Env:GIT_CONFIG_PARAMETERS`, `[Environment]::SetEnvironmentVariable`, script `python` con `subprocess`) e `--no-verify` eseguito direttamente da operatore umano restano coperte dai limiti noti documentati in `docs/governance/regole_sviluppo_standard.md` §2.5.
- Su `dev/check_ambiente.py`, se `python_upgraded=True` e `commit_ok=False`, `cmd_verify` restituisce `20` (avviso ricreazione `.venv`); al riallineamento successivo il controllo `25` viene rieseguito.
- Dentro la sandbox Windows di Antigravity, `test_git_rispetta_esito_pre_commit` richiede esecuzione fuori sandbox per via di MSYS2/`sh.exe` (`0xC0000022`).
- Impronte calcolate sui file su disco (fine riga locali).

## 5. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
60042F8CE903286D  .githooks/pre-commit
91271BBEF0D98909  .gitattributes
3766E19B1FCD412A  dev/controllo_commit.py
73BD9BEFA004281D  dev/check_ambiente.py
340AF754957EBC52  .agents/commit_guard.py
1BCC08DC65B6E85B  .agents/hook_pre_tool_use.py
574FD9F7C9670BC5  docs/governance/regole_sviluppo_standard.md
D29757F793415FBC  tests/test_hooks_lucchetti.py
5A75B2F35577E780  tests/accettazione/test_accettazione_c1_controllo_commit.py
5062AB5E49347D03  tests/accettazione/test_accettazione_c1b_correzioni.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push del blocco C1 + C1b ammesso** (dopo `AUTORIZZO` nella chat di lavoro), includendo i 10 file sopra e questa ricevuta. Il primo commit sarà esso stesso la prova end-to-end del nuovo `.githooks/pre-commit` su questo repository.
- **Dopo il commit + push:** aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarlo subito con un proprio `commit + push` (regola M3); sull'altro PC (`UFFICIO`) lanciare `python dev/controllo_commit.py --installa` (simulazione) e poi `--installa --write`.
- Modello consigliato per il passo successivo: **`High`** per il commit nella chat di lavoro e per la progettazione del kit postazione.
