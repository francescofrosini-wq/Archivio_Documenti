# Ricevuta di Revisione — Comando hash LF (`--impronta`) e lettore ricevute (criteri I1–I8)

- **Data/ora:** 2027-01-02 09:17 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Claude Opus (High)`**
  - Livello dichiarato: **High**. La ricevuta sostituita era stata emessa a `XHigh`; questo giro non tocca cifratura, permessi o hook di blocco (solo lettore ricevute, comando in sola lettura e avvisi), quindi `High` è ritenuto adeguato. Secondo parere `XHigh` facoltativo (`piano_b.md` opzione a).
- **Branch / base:** `feat/sync-cifrato` (modifiche locali su commit `e5dc4a7`)
- **Sostituisce:** `ricevuta_ruolo_e_ricevute_2027-01-02.md`
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_hardening_lettore_2027-01-02.md` per hardening lettore ricevute H1–H6; i 12 file invariati restano coperti dalla nuova ricevuta)*

---

## 1. Flusso seguito
1. Causa individuata dal revisore: le ricevute del 2027-01-01 usavano impronte sui byte `CRLF`, lo script le calcola su `LF` (risolto con `ricevuta_riallineamento_impronte_2027-01-02.md`).
2. Criteri d'ufficio **I1–I8** approvati dall'utente; test del revisore `tests/accettazione/test_accettazione_impronte_ricevute.py` scritti prima del codice: primo giro **9 falliti / 4 passati / 1 saltato**.
3. La chat di sviluppo ha implementato senza modificare il test (impronta `f066dbf0797b9f00` invariata dalla stesura).
4. Verifica finale del revisore su disco (questa ricevuta).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `tests/accettazione/test_accettazione_impronte_ricevute.py` | **`14 passed in 7.04s`** (incluso il controllo "modulo estratto = area critica", prima saltato) — **`VERIFICATO`** |
| `pytest -q` (suite completa, sandbox) | `1 failed, 551 passed, 1 skipped, 1 warning in 103.01s`; unico errore il noto `test_git_rispetta_esito_pre_commit` (`sh.exe` `0xC0000022` in sandbox) — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| Lettura riga per riga delle modifiche | Spostamento del lettore in `dev/verifica_ricevuta_parser.py` con soli cambi di nome; novità limitate a I1–I8 — **`VERIFICATO`** |
| `verifica_ricevuta.py --tutti` sul repository reale | Uscita `0`, nessun `[RIFIUTATO]` né `[AVVISO]` — **`VERIFICATO`** |
| `--impronta` sui 10 file invariati di `ricevuta_ruolo_e_ricevute` | Impronte identiche a quelle registrate — **`VERIFICATO`** |
| Impronta di `dev/verifica_ricevuta.py` calcolata in modo indipendente | `8f86b63fc64e84a7`, coincide con `--impronta` — **`VERIFICATO`** |
| `test_git_rispetta_esito_pre_commit` fuori sandbox | Da confermare nel pre-commit reale — **`NON VERIFICABILE DA QUI`** |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **I1.** `python dev/verifica_ricevuta.py --impronta <file> [...]` stampa su stdout solo righe `<16 hex>  <percorso relativo alla radice>`, anche da sottocartella e con percorsi assoluti.
  - **I2.** Calcolo normalizzato `LF` identico a `--staged`: la riga incollata tale e quale in una ricevuta VERDE fa passare il commit anche per file `CRLF`.
  - **I3.** File mancante, fuori dal repository o cartella: messaggio `[ERRORE]` in italiano su stderr, nessuna impronta, uscita `1`; i file validi vengono comunque stampati.
  - **I4.** Sola lettura: nessun cambio a file, indice o stato Git.
  - **I5.** `dev/verifica_ricevuta.py` `334` righe (era `395`), `dev/verifica_ricevuta_parser.py` `136` righe; il modulo è in `COMMON_CRITICAL_FILES` e la sua modifica senza ricevuta è bloccata.
  - **I6.** `template_ricevuta_revisione.md` indica `--impronta` e il calcolo `LF`.
  - **I7.** `--tutti` aggiunge "(differenza solo di fine riga CRLF/LF)" quando è il caso; resta un rifiuto; nessuna nota per modifiche reali.
  - **I8.** Titoli di livello 1 con la parola "impronte" non interrompono più la lettura dell'esito; le sezioni ignorate per etichetta `#` di altro repository in ricevute attive producono `[AVVISO]` con ricevuta ed etichetta.
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** hook `sh.exe` reale fuori sandbox.

## 4. Limiti residui dichiarati
- Restano validi i limiti della ricevuta sostituita (hook `.agents/` come rete di sicurezza *fail-open*; impronte come prova di coerenza, non firma crittografica; allineamento `Kit_Postazione` e `~/.gemini/GEMINI.md` su `CASA` e `UFFICIO`).
- Per il riuso in `Kit_Postazione` copiare **insieme** `dev/verifica_ricevuta.py`, `dev/verifica_ricevuta_parser.py` e `dev/controllo_commit.py`: senza il modulo lo script si ferma con errore (comportamento prudente, blocca il commit).
- Con percorsi inesistenti scritti con maiuscole/minuscole diverse dalla radice, `--impronta` può dire "fuori dal repository" invece di "mancante" (solo testo del messaggio; nessuna impronta stampata in entrambi i casi).

## 5. Impronte dei file revisionati (SHA-256 LF, primi 16 caratteri)
Righe generate con `python dev/verifica_ricevuta.py --impronta` e controllate a campione con calcolo indipendente.
```text
8f86b63fc64e84a7  dev/verifica_ricevuta.py
450d2ca8e61d85c1  dev/verifica_ricevuta_parser.py
aba9b6d7698f6733  docs/governance/template_ricevuta_revisione.md
f066dbf0797b9f00  tests/accettazione/test_accettazione_impronte_ricevute.py
66bec1e65b8e7755  .agents/commit_guard.py
99ebadafc46602ac  .agents/hook_pre_tool_use.py
7b685ed99d901d12  dev/controllo_commit.py
3915f3714aa6f98a  dev/aree_critiche.json
4d9b068f98e053fd  docs/governance/carta_del_ruolo.md
b1a63e7ec554b9a6  docs/governance/GLOBAL_GEMINI.md
adc4b14df9b41adf  docs/governance/regole_sviluppo_standard.md
6d99c64449e3b0f1  tests/test_hooks_lucchetti.py
fb52caa202d23f70  tests/accettazione/test_accettazione_ruolo_e_ricevute.py
fb9ce096f4103563  tests/accettazione/test_accettazione_ruolo_e_ricevute_fix.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push su `feat/sync-cifrato` ammesso** (dopo `AUTORIZZO` nella chat di lavoro) di: `dev/verifica_ricevuta.py`, `dev/verifica_ricevuta_parser.py` (nuovo), `docs/governance/template_ricevuta_revisione.md`, `tests/accettazione/test_accettazione_impronte_ricevute.py` (nuovo), questa ricevuta e `ricevuta_ruolo_e_ricevute_2027-01-02.md` (solo riga esito marcata `SOSPESA`). Prima del commit: `python dev/verifica_ricevuta.py --staged` e `--tutti` senza `[RIFIUTATO]`. Subito dopo il push, aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarla con un proprio `commit + push`.
- Modello consigliato per il passo successivo: **`High`** per commit/push e `STATO_CORRENTE.md`; ripresa della tappa prodotto **`T1a-v0.1.1`**.
