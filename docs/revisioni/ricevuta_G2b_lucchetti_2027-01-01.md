# Ricevuta di Revisione — Blocco G2, secondo giro (lucchetti automatici `.agents/`)

- **Data/ora:** 2027-01-01 16:08 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **Claude Opus (High)** (XHigh non disponibile per Claude)
- **Sostituisce:** `ricevuta_G2_lucchetti_2027-01-01.md` (SOSPESA)
- **Branch / base:** `feat/sync-cifrato`, modifiche locali non committate sopra `fc2f176`
- **Esito revisore:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_ruolo_e_ricevute_2027-01-02.md` per modifica di `.agents/hook_pre_tool_use.py` e `tests/test_hooks_lucchetti.py`)*
- **Firma finale richiesta:** secondo parere **Gemini XHigh** prima del commit (perimetro permessi/sicurezza)

---

## 1. Flusso seguito
1. Primo giro: 33 test del revisore (`test_accettazione_g2_lucchetti.py`) → verdi dopo correzioni.
2. Secondo parere Gemini XHigh: buchi reali nei permessi → confermati dal revisore con simulazioni su disco.
3. Secondo giro: 53 nuovi controlli (`test_accettazione_g2b_lucchetti.py`) → **32 rossi** sul codice precedente.
4. Gemini (sviluppo) ha corretto `.agents/hook_common.py`, `.agents/hook_pre_tool_use.py`, creato `.agents/shell_guard.py` e adattato i propri `tests/test_hooks_lucchetti.py`, **senza toccare** `tests/accettazione/` e `docs/revisioni/` (date e impronte invariate).
   - Nota: l'utente ha dato `AUTORIZZO` generale; Gemini aveva annunciato 3 file e ne ha scritti 4 (`shell_guard.py` in più, estratto per rispettare il limite righe).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa) | `316 passed, 1 warning` — **VERIFICATO** |
| `tests/accettazione/` + ratchet | `86 passed` — **VERIFICATO** |
| `ruff check .` | `All checks passed!` — **VERIFICATO** |
| File nuovi entro limite righe | `shell_guard.py` 358, `hook_common.py` 339, `hook_pre_tool_use.py` 173 — **VERIFICATO** |
| Test del revisore non modificati | date 15:28 / 15:51 e impronte invariate — **VERIFICATO** |
| Lettura del codice corretto | analisi per segmenti/virgolette, Git con opzioni globali, Python via AST: correzione strutturale, non su misura dei test — **VERIFICATO** |
| Formato reale di `lastUserInput` | **NON VERIFICABILE DA QUI** (coperti entrambi i formati) |

## 3. Criteri d'ufficio ora soddisfatti
- Cartella `scratch/` della chat ammessa senza `AUTORIZZO`; fuori resta bloccato.
- Soglia modello solo per audit/revisione (anche in inglese e dentro script di workflow); subagent normali liberi, anche con la parola "verifica".
- `SEGUE`, `STOP`, `AUTORIZZO` riconosciuti nel formato reale; `AUTORIZZO` valido **solo come prima riga**.
- `AUTORIZZO <file>`: non vale per omonimi fuori progetto; non sblocca modifiche da terminale (chiede conferma).
- Revisore: nessuna modifica di file o Git dal terminale, nemmeno con `AUTORIZZO`; Git in sola lettura libero.
- Registro chat assente/illeggibile: scritture bloccate, terminale con conferma obbligatoria.
- Niente falsi allarmi su `.replace(`, `open(..., 'r')`, `<...>` tra virgolette.

## 4. Limiti residui (da dichiarare nelle regole — Blocco G3)
- **Aggiramento in due passi (provato):** scrivere uno script in `scratch/` (ammesso) e poi eseguirlo, oppure passare codice Python da tastiera (`... | python -`): il lucchetto non legge il contenuto. Vale per sviluppo e revisore.
- Script Python su file (es. `python dev/x.py` senza `--write`) non vengono ispezionati.
- Riconoscimento audit basato su parole: un audit descritto con parole neutre non attiva la soglia.
- Hook di workspace **fail-open** per scelta di Antigravity (errore, Python mancante, timeout → l'azione passa).
- `STATO_CORRENTE.md` e note append-only restano sotto `AUTORIZZO` (scelta prudente del revisore; la regola in `GLOBAL_GEMINI.md` va allineata in G3).
- Comportamento degli hook dentro i subagent figli: **NON VERIFICABILE DA QUI**.
- In sintesi: **rete di sicurezza contro errori e distrazioni, non barriera contro aggiramenti intenzionali.**

## 5. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
86AADCD2A7CA090C  .agents/hooks.json
455EC7CA344BA982  .agents/hook_common.py
C6F636CB8D743F62  .agents/hook_pre_invocation.py
44455ABE5259F94F  .agents/hook_pre_tool_use.py
2C6F6F52988D5ECA  .agents/hook_session_start.py
B435527BE03B8FC8  .agents/shell_guard.py
1EC8F883228BDDE4  tests/accettazione/__init__.py
92362009F9E4FBC3  tests/accettazione/test_accettazione_g2_lucchetti.py
CCAC3AC99C436361  tests/accettazione/test_accettazione_g2b_lucchetti.py
5083AB21895267A2  tests/test_hooks_lucchetti.py
EB82F85BA443FA60  tests/test_verifica_audit_delegation.py
F9A6E74D7B2FC8C9  dev/verifica_audit_subagent.py
```
Se una di queste impronte cambia prima del commit, la ricevuta non vale più per quel file.

## 6. Via libera
- ✅ Commit + push di G2 ammesso **solo dopo** firma verde di Gemini XHigh, includendo `.agents/` (6 file), `tests/accettazione/`, `docs/revisioni/` (entrambe le ricevute), i test di Gemini, `dev/verifica_audit_subagent.py` e `STATO_CORRENTE.md`.
- Modello consigliato per Blocco G3: **`High`**.
