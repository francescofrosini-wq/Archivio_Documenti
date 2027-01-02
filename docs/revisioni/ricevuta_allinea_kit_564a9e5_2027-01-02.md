# Ricevuta di Revisione — Allineamento a `Kit_Postazione` `main` `564a9e5` (regola unica `verifica_ricevuta`, `parser`, `controllo_commit` e test `CR-3`/`H3`)

- **Data/ora:** 2027-01-02 12:17 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — verifica e audit dei diff eseguiti con **`Gemini Helium (XHigh)`** (aggiornamento test di accettazione, riesecuzione controlli e stesura ricevuta eseguiti subito dopo con **`Gemini Helium (High)`**)
- **Branch / base:** `feat/sync-cifrato` (modifiche locali su commit `98ccf97`)
- **Sostituisce:** `ricevuta_governance_allinea_2027-01-02.md`
- **Esito:** 🟢 **VERDE**

---

## 1. Perimetro verificato
1. I 3 file già aggiornati su disco da `Kit_Postazione` `main` `564a9e5` (Opzione A scelta dall'utente): `dev/controllo_commit.py`, `dev/verifica_ricevuta.py`, `dev/verifica_ricevuta_parser.py`.
2. I 2 test di accettazione riallineati alla regola unica di `Kit_Postazione` `564a9e5`:
   - `tests/accettazione/test_accettazione_ruolo_e_ricevute.py` (`CR-3`: rimossa eccezione `· 🔴 **ROSSO** (commercializzazione)` dalla ricevuta `g2b`, aggiornata docstring e aggiunto caso negativo parametrizzato in `test_cr3_ricevuta_rossa_non_autorizza_area_critica`).
   - `tests/accettazione/test_accettazione_lettore_hardening.py` (`H3`: aggiornata docstring e test `test_h3_propagazione_transitiva_sostituzioni` con impronte valide su `r_a.md`/`r_b.md`, verifica propagazione transitiva `VERDE` `A → B → C` e non propagazione da `B` `ROSSO`; inoltre aggiunte impronte valide su `r_new.md`/`r_b.md` e controlli espliciti su `r_orig.md`/`ciclo` nei due test `H3` adiacenti perché non restino verdi per caso grazie a `entries=[]`).
3. Gli 11 file invariati ereditati da `ricevuta_governance_allinea_2027-01-02.md` (tutte le impronte LF riverificate uguali con `--impronta`).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| Diff e dimensioni dei 3 file `dev/` e dei 2 test modificati | `controllo_commit.py` `145` righe, `verifica_ricevuta.py` `374/400`, `verifica_ricevuta_parser.py` `315/400`, `test_accettazione_ruolo_e_ricevute.py` `370/400`, `test_accettazione_lettore_hardening.py` `349/400` — **`VERIFICATO`** |
| `pytest -q` (suite completa, sandbox) | **`1 failed, 577 passed, 1 skipped, 1 warning in 129.74s`**; unico errore il noto `test_git_rispetta_esito_pre_commit` (`sh.exe` `0xC0000022` in sandbox) — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` (`exit 0`) — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | `[OK]` nessun segreto rilevato (`exit 0`) — **`VERIFICATO`** |
| `dev/verifica_ricevuta.py --tutti` (stato indice corrente pre-staging) | `exit 0`, `Ricevute attive: 2 | Ricevute totali: 18 | File tracciati non coperti: 137`, zero `[RIFIUTATO]` — **`VERIFICATO`** |
| `test_git_rispetta_esito_pre_commit` fuori sandbox | Da confermare nel pre-commit reale — **`NON VERIFICABILE DA QUI`** |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - `dev/controllo_commit.py`: solo docstring/help aggiornati con `ricevute`.
  - `dev/verifica_ricevuta.py`: delega risoluzione ricevute a `resolve_receipts()`, rifiuta ricevute `VERDE` prive di impronte anche in `--staged`, verifica le impronte delle ricevute `VERDE` staged (`_check_entries`), usa `_tracked_map` in `--staged` e `--tutti`.
  - `dev/verifica_ricevuta_parser.py`: rimossa eccezione `_CR3_COMM_RED_RE`; `parse_esito_status()` restrittiva (`_VERDE_PREFIX_RE` + `_BLOCKING_ESITO_RE`); strip BOM UTF-8 e `\r`; reset etichetta `#` a chiusura fence; `resolve_receipts()` transitiva su `VERDE`/`SOSPESA` con controllo ambiguità percorsi e cicli.
  - `CR-3` e `H3` nei test di accettazione riallineati e verificati verdi senza falsi positivi da `entries=[]`.
- **NON VERIFICATO:** nessuno sui file nel perimetro.
- **NON VERIFICABILE DA QUI:** hook `sh.exe` reale fuori sandbox (`test_git_rispetta_esito_pre_commit`); verifica `--staged` e `--tutti` dopo `git add` (spetta alla chat di sviluppo prima del commit, poiché `RUOLO REVISORE` non modifica l'indice Git).

## 4. Limiti residui dichiarati
- Sul disco sono presenti 3 backup non tracciati `dev/*.20270102_120813.bak`: **non** includerli nel commit.
- `tests/accettazione/test_accettazione_ruolo_e_ricevute_fix.py:5` cita la vecchia impronta `FB52CAA202D23F70` solo in docstring (non modificato per evitare un cambio inutile a un file invariato).
- Nota tecnica minore: `dev/verifica_ricevuta_parser.py:126` (`_extract_replaces_from_esito`) rimuove i backtick attorno ai nomi `.md` prima di scartare gli span tra backtick; un esempio inline del tipo ``(es. sostituisce `r_orig.md`)`` dentro `Esito:` verrebbe quindi letto come sostituzione.
- Restano invariati gli altri limiti dichiarati nelle ricevute precedenti (allineamento `UFFICIO`, `check_ambiente.py`, commercializzazione pubblica `v1.0.0` 🔴 **ROSSO** da `ricevuta_riallineamento_impronte_2027-01-02.md`).

## 5. Impronte dei file revisionati (SHA-256 LF, primi 16 caratteri)
Righe generate direttamente con `python dev/verifica_ricevuta.py --impronta`.
```text
18affe315fb3d873  dev/controllo_commit.py
b74985e5326c0274  dev/verifica_ricevuta.py
6733d321757c0ddd  dev/verifica_ricevuta_parser.py
814deab5f7872c26  tests/accettazione/test_accettazione_ruolo_e_ricevute.py
92bf2ecf4f7e5acd  tests/accettazione/test_accettazione_lettore_hardening.py
d206a6d355eadb78  docs/governance/carta_del_ruolo.md
f7c344be394b09b8  docs/governance/regole_sviluppo_standard.md
d274d8165dd022d0  docs/governance/template_ricevuta_revisione.md
38c876bf7329c262  docs/governance/flusso_rilascio_e_sessioni.md
b1a63e7ec554b9a6  docs/governance/GLOBAL_GEMINI.md
f066dbf0797b9f00  tests/accettazione/test_accettazione_impronte_ricevute.py
66bec1e65b8e7755  .agents/commit_guard.py
99ebadafc46602ac  .agents/hook_pre_tool_use.py
3915f3714aa6f98a  dev/aree_critiche.json
6d99c64449e3b0f1  tests/test_hooks_lucchetti.py
fb9ce096f4103563  tests/accettazione/test_accettazione_ruolo_e_ricevute_fix.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push su `feat/sync-cifrato` ammesso** (dopo `AUTORIZZO` nella chat di sviluppo) dei **7 file**: `dev/controllo_commit.py`, `dev/verifica_ricevuta.py`, `dev/verifica_ricevuta_parser.py`, `tests/accettazione/test_accettazione_ruolo_e_ricevute.py`, `tests/accettazione/test_accettazione_lettore_hardening.py`, `docs/revisioni/ricevuta_governance_allinea_2027-01-02.md` (marcata `SOSPESA`) e questa ricevuta.
- Prima del commit (dopo `git add` dei soli 7 file): eseguire `python dev/verifica_ricevuta.py --staged` e `python dev/verifica_ricevuta.py --tutti` verificando uscita `0` senza `[RIFIUTATO]`. Subito dopo il push, aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarla con un proprio `commit + push`.
- Modello consigliato per il passo successivo: **`High`** per commit/push, eventuale pulizia dei `.bak` (con `AUTORIZZO`) e aggiornamento `STATO_CORRENTE.md`.
