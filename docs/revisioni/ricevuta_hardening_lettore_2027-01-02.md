# Ricevuta di Revisione — Hardening lettore ricevute (criteri H1–H6, secondo parere)

- **Data/ora:** 2027-01-02 09:45
- **Revisore:** chat separata con `RUOLO REVISORE` — verifica e audit eseguiti con **`Gemini Helium (XHigh)`** (stesura documentale ricevuta eseguita subito dopo con **`Gemini Helium (High)`**)
- **Branch / base:** `feat/sync-cifrato` (modifiche locali su commit `8fdf67a`)
- **Sostituisce:** `ricevuta_impronta_e_lettore_2027-01-02.md`
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_governance_allinea_2027-01-02.md` per allineamento di 3 file `docs/governance/` + `flusso_rilascio_e_sessioni.md`; i 12 file invariati restano coperti dalla nuova ricevuta)*

---

## 1. Flusso seguito
1. Secondo parere indipendente (`XHigh`) sui commit `db38261` (riallineamento 63 impronte `LF`: confermato `63/63`) e `c33cf8c` (comando `--impronta` e refactor `dev/verifica_ricevuta_parser.py`).
2. Individuate 5 falle reali nel lettore ricevute (`Esito` multipli / in blocchi di codice, `Esito` con parole parziali o parentesi ignorate, `Sostituisce:` da citazioni / cicli / catene, `#` vuoto e silenzio `--staged` / duplicati discordanti, sezione `# 4. Impronte` di livello 1 ignorata).
3. Scritti i test rossi `H1–H6` in `tests/accettazione/test_accettazione_lettore_hardening.py` (impronta `35d6971d66b8f6ce`): primo giro **`22 failed, 3 passed in 18.15s`**.
4. La chat di sviluppo ha corretto `dev/verifica_ricevuta.py` e `dev/verifica_ricevuta_parser.py` senza modificare alcun test di accettazione.
5. Verifica finale del revisore su disco con prove extra (`audit_hardening.py`) e riesecuzione completa di test, Ruff e `verifica_ricevuta.py`.

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| Integrità test del revisore (`H1–H6`, `I1–I8`) | `35d6971d66b8f6ce` e `f066dbf0797b9f00` invariati dalla stesura — **`VERIFICATO`** |
| 4 file test di accettazione (`H1–H6`, `I1–I8`, `CR-1..CR-7`, Fix `F1–F5`) | **`103 passed in 73.48s`** — **`VERIFICATO`** |
| `pytest -q` (suite completa, sandbox) | `1 failed, 576 passed, 1 skipped, 1 warning in 122.51s`; unico errore il noto `test_git_rispetta_esito_pre_commit` (`sh.exe` `0xC0000022` in sandbox) — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/verifica_ricevuta.py --tutti` e `python -m dev.verifica_ricevuta --tutti` | Uscita `0`, `Ricevute attive: 2 | Ricevute totali: 16 | File tracciati non coperti: 138`, zero `[RIFIUTATO]` né `[AVVISO]` — **`VERIFICATO`** |
| Controllo dimensionale | `dev/verifica_ricevuta.py` `394/400` righe, `dev/verifica_ricevuta_parser.py` `227/400`, test `H1–H6` `327/400` — **`VERIFICATO`** |
| Prove extra (`audit_hardening.py`) | Ciclo 3 nodi, catena 4 nodi, `#` vuoto in `--staged`, `# Backend` su area critica in `--staged`, esempio H1 con hash finto, duplicati coerenti `16/64 hex` e `new` con errore che sostituisce `old`: tutti gestiti correttamente — **`VERIFICATO`** |
| `test_git_rispetta_esito_pre_commit` fuori sandbox | Da confermare nel pre-commit reale — **`NON VERIFICABILE DA QUI`** |
| Symlink e junction Windows reali in `--impronta` | Sandbox nega permessi (`WinError 1314` / `Accesso negato`) — **`NON VERIFICABILE DA QUI`** |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **Riallineamento `db38261`:** `63/63` impronte identiche ai contenuti originali del 2027-01-01 (`46` file `CRLF` + `17` già `LF`, `0` modifiche).
  - **H1:** righe `Esito` dentro blocchi di codice ignorate; più righe `Esito` discordanti gestite fail-closed (mai `VERDE`).
  - **H2:** confini di parola (`\bverde\b`, `\brosso\b`, `\bsospesa\b`), nessuna rimozione cieca delle parentesi; eccezioni mirate `_CR3_SOST_NOTE_RE` e `_CR3_COMM_RED_RE` solo per compatibilità con `CR-3` (`ROSSO (sicurezza)` resta `ROSSO`).
  - **H3:** `Sostituisce:` ignora blocchi di codice, testo barrato, backtick di esempio e negazioni; rifiuta cicli reciproci o a più nodi; una ricevuta sostituita non ne sospende una terza.
  - **H4:** riga `#` vuota rifiutata anche in `--staged`; etichetta `#` esterna emette `[AVVISO]` anche in `--staged`; duplicati discordanti rifiutati (coerenti `16/64 hex` mantengono il più lungo).
  - **H5:** titolo livello 1 con "impronte" resta innocuo; sezione livello 1 seguita da blocco con impronte non viene ignorata in silenzio.
  - **H6:** `python -m dev.verifica_ricevuta --tutti` funziona; assenza di `verifica_ricevuta_parser.py` esce `1` con messaggio chiaro in italiano senza traceback grezzo.
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** hook `sh.exe` reale fuori sandbox; symlink/junction reali Windows in `--impronta`.

## 4. Limiti residui dichiarati
- `dev/verifica_ricevuta.py` ha solo **`6` righe di margine** (`394/400`): al prossimo intervento estrarre un helper prima di aggiungere logica.
- Sfumature testuali rare residue: `'NON (ancora) VERDE'` con parentesi interposta risulta `VERDE` (scelta per preservare il controllo `H2` sulle parentesi); `'non ha mai sostituito r_orig.md'` (participio) in `- **Sostituisce:**` estrae `r_orig.md`; `sostituisce \`vecchia.md\`` tra backtick in `Esito:` viene ignorato (comportamento prudente: lascia attiva la ricevuta aggiuntiva).
- In `ricevuta_riallineamento_impronte_2027-01-02.md` riga 15 la prosa indica "51 file" anziché 48 righe `[RIFIUTATO]` su `581cc00` (`46` file interni unici `CRLF` + `backend/server.py` duplicato + `../Archivio_BackOffice/.gitignore`): imprecisione solo descrittiva, le `63/63` impronte sono corrette.
- `--impronta` legge i byte su disco e non lo stage: ricordare di eseguire `git add` prima di `--impronta` (se un file cambia dopo `git add`, `--staged` resta comunque bloccato in modo prudente).
- Restano invariati i limiti delle ricevute precedenti (`CR-1..CR-7`, `I1–I8`, allineamento `Kit_Postazione` e `~/.gemini/GEMINI.md` su `CASA` e `UFFICIO`).

## 5. Impronte dei file revisionati (SHA-256 LF, primi 16 caratteri)
Righe generate direttamente con `python dev/verifica_ricevuta.py --impronta`.
```text
e2c2c491cc7e5841  dev/verifica_ricevuta.py
9af98d05edb54dd3  dev/verifica_ricevuta_parser.py
aba9b6d7698f6733  docs/governance/template_ricevuta_revisione.md
f066dbf0797b9f00  tests/accettazione/test_accettazione_impronte_ricevute.py
35d6971d66b8f6ce  tests/accettazione/test_accettazione_lettore_hardening.py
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
- ✅ **Commit + push su `feat/sync-cifrato` ammesso** (dopo `AUTORIZZO` nella chat di lavoro) di: `dev/verifica_ricevuta.py`, `dev/verifica_ricevuta_parser.py`, `tests/accettazione/test_accettazione_lettore_hardening.py` (nuovo), questa ricevuta e `ricevuta_impronta_e_lettore_2027-01-02.md` (**solo riga `Esito` marcata `SOSPESA`**).
- Prima del commit: verificare `python dev/verifica_ricevuta.py --staged` e `--tutti` senza `[RIFIUTATO]`. Subito dopo il push, aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarla con un proprio `commit + push`.
- Quando si aggiorna `Kit_Postazione`, copiare **insieme** `dev/verifica_ricevuta.py`, `dev/verifica_ricevuta_parser.py` e `dev/controllo_commit.py`.
- Modello consigliato per il passo successivo: **`High`** per commit/push e `STATO_CORRENTE.md`.
