# Ricevuta di Revisione — Blocco G3 (governance: limiti dei lucchetti e ricevuta obbligatoria)

- **Data/ora:** 2027-01-01 17:23 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **Claude Opus (High)** (soglia `High` sufficiente: blocco "solo documenti", nessuna modifica a `.agents/`)
- **Branch / base:** `feat/sync-cifrato`, modifiche locali non committate sopra `58aeff6`
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_ruolo_e_ricevute_2027-01-02.md` per modifica di `GLOBAL_GEMINI.md` e `regole_sviluppo_standard.md`)*

---

## 1. Flusso seguito
1. Criteri d'ufficio concordati con l'utente (decisioni: G3 solo documenti; `STATO_CORRENTE.md` e note `Promemoria:` restano sotto `AUTORIZZO`; impronte controllate a mano, script automatico solo come promemoria).
2. Test del revisore scritti in `tests/accettazione/test_accettazione_g3_governance.py` (33 controlli): **26 rossi / 7 verdi** sul codice iniziale (i 7 verdi confermano che il lucchetto reale già si comporta come la regola da scrivere).
3. Gemini (sviluppo) ha aggiornato i documenti fino al verde, senza modificare il test del revisore.
4. Primo controllo del revisore: 🟡 per 2 punti (obbligo ricevuta in `GLOBAL_GEMINI.md` esteso a qualsiasi commit; numeri test ricopiati in `STATO_CORRENTE.md`) → corretti da Gemini.
5. Verifica finale su disco (questa ricevuta).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa) | `349 passed, 1 warning` — **`VERIFICATO`** |
| `tests/accettazione/` + `tests/test_file_size_ratchet.py` | `119 passed` — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| Test del revisore non modificato | impronta `F32F54F5E0A3B94D` invariata dalla scrittura (17:12) — **`VERIFICATO`** |
| `.agents/` invariato rispetto a `58aeff6` | `git diff --quiet 58aeff6 -- .agents` exit `0`; 6 impronte uguali alla ricevuta G2b — **`VERIFICATO`** |
| `GLOBAL_GEMINI.md` compatto | 47 righe (max 50) — **`VERIFICATO`** |
| `STATO_CORRENTE.md`: numeri test rieseguiti e promemoria copia `v2027-01-01.4` su entrambi i PC | `349 passed` (17:21); annotazione presente — **`VERIFICATO`** |
| Copia in `~/.gemini/GEMINI.md` | non ancora eseguita (azione post-commit) — **`NON VERIFICABILE DA QUI`** |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **A/B.** Sezione `2.5 Lucchetti Automatici (.agents/)` in `regole_sviluppo_standard.md`: "rete di sicurezza, non barriera", 5 limiti noti e 4 divieti a copertura.
  - **C.** Nessuna deroga "senza `AUTORIZZO`" residua su `STATO_CORRENTE.md` e promemoria (unica eccezione: script di sola lettura in `scratch/`); ogni istruzione di aggiornamento cita `AUTORIZZO`; lucchetto reale coerente.
  - **D.** `template_ricevuta_revisione.md` con voci fisse; obbligo di ricevuta verde con impronte corrispondenti e marcatura `SOSPESA` senza cancellazione in `flusso_rilascio_e_sessioni.md` §4.3; richiamo in `GLOBAL_GEMINI.md` limitato ai blocchi sottoposti a revisione.
  - **E.** `Governance-Version` `2027-01-01.4`; rimando ai lucchetti in `GLOBAL_GEMINI.md`; promemoria `DEV-18` (`verifica_ricevuta`) in `docs/idee_e_promemoria.md`.
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** allineamento di `~/.gemini/GEMINI.md` su `CASA` e `UFFICIO` (da fare dopo il commit).

## 4. Limiti residui dichiarati
- I lucchetti restano una **rete di sicurezza**, non una barriera: i limiti ora sono scritti nelle regole, ma non sono stati eliminati nel codice.
- Con `STATO_CORRENTE.md` sotto `AUTORIZZO`, ogni aggiornamento della lavagna (anche a `APRI SESSIONE` e in pausa) richiede il permesso esplicito: scelta voluta dall'utente, costa un passaggio in più.
- Le impronte qui sotto sono calcolate sui file così come sono su disco a `CASA` (fine riga locali). Sull'altro PC, dopo il checkout, possono differire per i soli fine riga (`.gitattributes` con `eol=lf`): per confronti tra PC usare il contenuto Git del commit. Da gestire nello script `DEV-18`.
- `STATO_CORRENTE.md` è escluso dalle impronte (lavagna che cambia dopo ogni commit).

## 5. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
2C903106B89726E9  docs/governance/GLOBAL_GEMINI.md
ADD4C21D08B5E7DF  docs/governance/regole_sviluppo_standard.md
5B1E8592DC4C0641  docs/governance/flusso_rilascio_e_sessioni.md
51A2CC520598F9D2  docs/governance/template_ricevuta_revisione.md
499879318892B69D  docs/idee_e_promemoria.md
F32F54F5E0A3B94D  tests/accettazione/test_accettazione_g3_governance.py
```
Se una di queste impronte cambia prima del commit, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push del Blocco G3 ammesso** (dopo `AUTORIZZO` nella chat di lavoro), includendo: i 6 file sopra, questa ricevuta (`docs/revisioni/ricevuta_G3_governance_2027-01-01.md`) e `STATO_CORRENTE.md`.
- **Dopo il commit:** copiare `docs/governance/GLOBAL_GEMINI.md` `v2027-01-01.4` in `~/.gemini/GEMINI.md` su `CASA` con l'ordine sicuro `--verifica` → backup `.bak` → `AUTORIZZO` → copia → nuovo `check_ambiente.py --verifica` (exit `0`); su `UFFICIO` al prossimo cambio PC.
- Modello consigliato per il passo successivo: **`High`** (commit e copia governance); per la ripresa prodotto `MIG-24/25/26` vedere la tabella unica modelli.
