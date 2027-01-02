# Ricevuta di Revisione — Blocco G2 (lucchetti automatici `.agents/`)

> [!WARNING]
> **RICEVUTA SOSPESA (2027-01-01 15:51)** — superata dal secondo parere Gemini XHigh, che ha trovato buchi reali nei permessi (confermati dal revisore con simulazioni su disco). **Non vale come via libera al commit.** Nuovi test di accettazione: `tests/accettazione/test_accettazione_g2b_lucchetti.py`. Servirà una nuova ricevuta dopo le correzioni.

- **Data/ora:** 2027-01-01 15:37 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **Claude Opus (High)**
  - Livello dichiarato: **High**. Per permessi/sicurezza il minimo previsto è `XHigh`, non disponibile per Claude (massimo `High`); scelto un modello diverso da chi sviluppa (Gemini) per indipendenza. Secondo parere facoltativo: `piano_b.md` opzione (a).
- **Branch / base:** `feat/sync-cifrato`, modifiche locali non committate sopra `fc2f176`
- **Esito complessivo:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-01 15:51 da `ricevuta_G2b_lucchetti_2027-01-01.md`, a sua volta superata il 2027-01-02 da `ricevuta_ruolo_e_ricevute_2027-01-02.md`)*

---

## 1. Flusso seguito
1. Prima consegna G2 senza fermata per i test del revisore (fermata obbligatoria n. 1 non rispettata) → segnalato 🟡.
2. Il revisore ha scritto i test di accettazione `tests/accettazione/test_accettazione_g2_lucchetti.py` (33 controlli): **18 rossi / 15 verdi** sul codice iniziale.
3. Gemini ha corretto `.agents/hook_common.py` e `.agents/hook_pre_tool_use.py` senza modificare i test del revisore (file invariati: stessa data 15:28 e stesso hash).
4. Verifica finale del revisore su disco (questa ricevuta).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa) | `272 passed, 1 warning` — **VERIFICATO** |
| `tests/accettazione/` (33 controlli A–D) | tutti verdi — **VERIFICATO** |
| `ruff check .` | `All checks passed!` — **VERIFICATO** |
| `tests/test_file_size_ratchet.py` | verde — **VERIFICATO** |
| Test del revisore non modificati | data/dimensione/hash invariati — **VERIFICATO** |
| Comportamento reale degli hook in chat | blocco scritture del revisore fuori area e consenso in `tests/accettazione/` con `AUTORIZZO` osservati dal vivo — **VERIFICATO** |
| Formato reale di `lastUserInput` inviato da Antigravity | **NON VERIFICABILE DA QUI** (coperto dai test sia in formato semplice sia con involucro `<USER_REQUEST>` + blocchi tecnici) |

## 3. Criteri d'ufficio verificati
- **A.** Script di sola diagnosi ammessi senza `AUTORIZZO` solo in `artifactDirectoryPath/scratch/` (niente risalite `..`, niente altre cartelle "scratch").
- **B.** Soglia modello `High`/`XHigh` solo per subagent di verifica/audit; browser, ricerca e immagini non bloccati.
- **C.** `SEGUE`, `STOP` e `AUTORIZZO` riconosciuti anche nel formato reale dei messaggi; `AUTORIZZO` dentro un messaggio che termina con `SEGUE` non vale.
- **D.** Cancellazioni/spostamenti da terminale (`del`, `erase`, `rd`, `rmdir`, `ren`, `move`), Python inline con scrittura e `--write` chiedono conferma senza `AUTORIZZO`; comandi di sola lettura liberi.

## 4. Limiti residui (non bloccanti — da dichiarare nelle regole, es. Blocco G3)
- Il lucchetto è **basato su parole chiave**: è una rete di sicurezza, non una barriera. Prove extra del revisore ancora ammesse: alias PowerShell (`sc`, `ri`), `[IO.File]::WriteAllText`, script Python che scrivono senza `--write`.
- Subagent di audit descritti con parole diverse (es. "controlla il diff") non riconosciuti come audit; `run_workflow` non esamina il campo `Script`.
- Falso positivo minore: subagent browser con la parola "verifica" bloccato su chat `Medium`.
- Gli hook di workspace sono **fail-open** per scelta di Antigravity: se lo script va in errore, manca Python o scade il tempo, l'azione passa.
- Gli hook erano già attivi prima della revisione (file presenti su disco anche se non committati).

## 5. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
86AADCD2A7CA090C  .agents/hooks.json
0E5036ED290EBE4D  .agents/hook_common.py
C6F636CB8D743F62  .agents/hook_pre_invocation.py
2FBC48A4481143D2  .agents/hook_pre_tool_use.py
2C6F6F52988D5ECA  .agents/hook_session_start.py
1EC8F883228BDDE4  tests/accettazione/__init__.py
92362009F9E4FBC3  tests/accettazione/test_accettazione_g2_lucchetti.py
1123CCB2A4C51DB4  tests/test_hooks_lucchetti.py
EB82F85BA443FA60  tests/test_verifica_audit_delegation.py
F9A6E74D7B2FC8C9  dev/verifica_audit_subagent.py
```
Se una di queste impronte cambia prima del commit, la ricevuta non vale più per quel file.

## 6. Via libera
- ~~✅ Commit + push di G2 ammesso~~ → **SOSPESO** (vedi avviso in testa): commit solo dopo verde di `test_accettazione_g2b_lucchetti.py` e nuova ricevuta.
- Modello consigliato per il prossimo passo (Blocco G3): **`High`**.
