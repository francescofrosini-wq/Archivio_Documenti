# Ricevuta di Revisione — Allineamento documenti di governance (copia congiunta parser, `ricevute`, `--impronta` LF)

- **Data/ora:** 2027-01-02 10:19
- **Revisore:** chat separata con `RUOLO REVISORE` — verifica eseguita con **`Gemini Helium (XHigh)`** (stesura documentale ricevuta e marcatura `SOSPESA` eseguite subito dopo con **`Gemini Helium (High)`**)
- **Branch / base:** `feat/sync-cifrato` (modifiche locali su commit `e1e537d`)
- **Sostituisce:** `ricevuta_hardening_lettore_2027-01-02.md`
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_allinea_kit_564a9e5_2027-01-02.md` per allineamento a `Kit_Postazione` `main` `564a9e5` di `dev/controllo_commit.py`, `dev/verifica_ricevuta.py`, `dev/verifica_ricevuta_parser.py` e riallineamento dei 2 test di accettazione; gli 11 file invariati restano coperti dalla nuova ricevuta)*

---

## 1. Perimetro verificato
1. In `Archivio_Documenti`: 4 documenti di governance aggiornati (`+5/-5`, nessuna modifica a codice applicativo né ai test del revisore).
2. In `C:\Sviluppo\Kit_Postazione`: controllo solo tramite metadati cartella (presenza e dimensioni byte), perché la sandbox blocca la lettura dei contenuti e di `.git` fuori dal workspace.

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| Diff completo dei 4 `.md` in `docs/governance/` | `+5/-5`, chirurgico e coerente — **`VERIFICATO`** |
| `pytest` guardiani + 4 file accettazione (`ratchet`, `hooks`, `CR-1..CR-7`, `F1–F5`, `I1–I8`, `H1–H6`) | **`121 passed in 77.02s`** — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| Presenza e dimensioni byte in `C:\Sviluppo\Kit_Postazione` | `carta_del_ruolo.md` (`3817`), `verifica_ricevuta.py` (`18127`), `verifica_ricevuta_parser.py` (`8731`) presenti e uguali agli altri 11 file comuni principali; diversi `.gitattributes` (`232`/`302`) e `ruff.toml` (`94`/`100`) — **`VERIFICATO`** (solo metadati) |
| Contenuti interni (SHA-256), `distribuisci_kit.py`, `test_kit_postazione.py`, `pytest`/`ruff` e `.git` in `C:\Sviluppo\Kit_Postazione` | `PermissionError [Errno 13]` fuori workspace in sandbox — **`NON VERIFICABILE DA QUI`** |
| `check_ambiente.py --verifica` (`~/.gemini/GEMINI.md` su `CASA`) | `Errno 13` in sandbox; confermato `exit 0` fuori sandbox dall'utente/chat di sviluppo — **`NON VERIFICABILE DA QUI`** (da sandbox) |

## 3. Esito per criteri d'ufficio
- **VERIFICATO (`Archivio_Documenti`):**
  - `docs/governance/regole_sviluppo_standard.md` §2.5 punto 6 include `ricevute` (`dev/verifica_ricevuta.py --staged`) e sia §2.5 sia §4 citano `dev/verifica_ricevuta_parser.py` (copia congiunta).
  - `docs/governance/carta_del_ruolo.md` cita `dev/verifica_ricevuta.py --staged` insieme a `dev/verifica_ricevuta_parser.py` (copia congiunta).
  - `docs/governance/template_ricevuta_revisione.md` specifica che `--impronta` richiede `dev/verifica_ricevuta_parser.py` nella stessa cartella `dev/` (copia congiunta).
  - `docs/governance/flusso_rilascio_e_sessioni.md` §4.3 specifica blob Git normalizzati `LF`, il comando `python dev/verifica_ricevuta.py --impronta` e la copia congiunta del parser.
  - I 12 file di codice/test/governance della ricevuta sostituita restano invariati e riportati sotto.
- **NON VERIFICATO:** nessuno su `Archivio_Documenti`.
- **NON VERIFICABILE DA QUI:** contenuto byte-a-byte, test e stato Git di `C:\Sviluppo\Kit_Postazione` (da verificare fuori sandbox o in chat dedicata aperta su `Kit_Postazione` prima del commit del kit).

## 4. Limiti residui dichiarati
- In `C:\Sviluppo\Kit_Postazione` restano da completare prima del commit e dell'attivazione pre-commit (`--installa --write`): verifica reale dei contenuti (`pytest`/`ruff`/SHA-256), creazione `.venv` locale minima e prima ricevuta verde in `Kit_Postazione/docs/revisioni/`.
- Restano invariati i limiti tecnici della ricevuta sostituita (`dev/verifica_ricevuta.py` `394/400` righe, `dev/check_ambiente.py` `1044/1051` righe, allineamento `UFFICIO` a `v2027-01-02.1`, telemetria `OFF` su `UFFICIO`, `test_git_rispetta_esito_pre_commit` in sandbox).

## 5. Impronte dei file revisionati (SHA-256 LF, primi 16 caratteri)
Righe generate direttamente con `python dev/verifica_ricevuta.py --impronta`.
```text
d206a6d355eadb78  docs/governance/carta_del_ruolo.md
f7c344be394b09b8  docs/governance/regole_sviluppo_standard.md
d274d8165dd022d0  docs/governance/template_ricevuta_revisione.md
38c876bf7329c262  docs/governance/flusso_rilascio_e_sessioni.md
b1a63e7ec554b9a6  docs/governance/GLOBAL_GEMINI.md
e2c2c491cc7e5841  dev/verifica_ricevuta.py
9af98d05edb54dd3  dev/verifica_ricevuta_parser.py
f066dbf0797b9f00  tests/accettazione/test_accettazione_impronte_ricevute.py
35d6971d66b8f6ce  tests/accettazione/test_accettazione_lettore_hardening.py
66bec1e65b8e7755  .agents/commit_guard.py
99ebadafc46602ac  .agents/hook_pre_tool_use.py
7b685ed99d901d12  dev/controllo_commit.py
3915f3714aa6f98a  dev/aree_critiche.json
6d99c64449e3b0f1  tests/test_hooks_lucchetti.py
fb52caa202d23f70  tests/accettazione/test_accettazione_ruolo_e_ricevute.py
fb9ce096f4103563  tests/accettazione/test_accettazione_ruolo_e_ricevute_fix.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push su `feat/sync-cifrato` in `Archivio_Documenti` ammesso** (dopo `AUTORIZZO` nella chat di sviluppo) dei 6 file: i 4 `.md` in `docs/governance/`, questa ricevuta e `ricevuta_hardening_lettore_2027-01-02.md` (solo riga `Esito` marcata `SOSPESA`). Prima del commit verificare `python dev/verifica_ricevuta.py --staged` e `--tutti` senza `[RIFIUTATO]`. Subito dopo il push, aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarla con un proprio `commit + push`.
- Modello consigliato per il passo successivo: **`High`** per commit/push e `STATO_CORRENTE.md`.
