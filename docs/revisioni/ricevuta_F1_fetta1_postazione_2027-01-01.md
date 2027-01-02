# Ricevuta di Revisione — Fetta 1 (postazione, `exit 25`, `Inno Setup 6`, `02_ricostruisci_progetti.bat`, `BackOffice`)

- **Data/ora:** 2027-01-01 21:08 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **Gemini Helium (High)**
- **Branch / base:** `feat/sync-cifrato`, modifiche locali non committate sopra `a8802c2` (+ repo esterno `Archivio_BackOffice` branch `main` sopra `a6d3f1c`)
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_riallineamento_impronte_2027-01-02.md`: solo riallineamento impronte al formato LF, contenuto dei file invariato)*

---

## 1. Flusso seguito
1. Diagnosi su disco dei 3 repository: `Rapportini` verificato su Git/GitHub (branch `dev` e `main`, pulito); `Archivio_BackOffice` integro in locale, collegato e inviato dall'utente su GitHub (`origin/main` → `a6d3f1c`).
2. Criteri d'ufficio **F1–F5** concordati con l'utente (`F2`: `main` per tutti e 3 i progetti).
3. Test rossi del revisore scritti in `tests/accettazione/test_accettazione_fetta1_postazione.py` (impronta `C77501FB6A0A2436`): primo giro `6 failed, 5 passed`.
4. Correzioni implementate nella chat di lavoro senza toccare `tests/accettazione/`.
5. Verifica finale su disco e riepilogo in questa ricevuta.

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa, sandbox) | `1 failed, 423 passed, 1 warning in 44.07s` (unico errore noto `sh.exe` `0xC0000022` in sandbox su `test_git_rispetta_esito_pre_commit`) — **`VERIFICATO`** |
| `test_git_rispetta_esito_pre_commit` (fuori sandbox) | `3 passed, 30 deselected in 0.85s` (**424/424 verdi**) — **`VERIFICATO`** |
| `tests/accettazione/test_accettazione_fetta1_postazione.py` | `11 passed in 0.59s` — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | `[OK]` nessun segreto/dato sensibile — **`VERIFICATO`** |
| Ratchet righe (`dev/check_ambiente.py`) | `1044` ≤ baseline `1051` (incluso in `pytest -q` verde) — **`VERIFICATO`** |
| Rilevamento reale `Inno Setup 6` su `CASA` | `{'label': 'Inno Setup 6', 'version': '6.7.3', 'winget_id': 'JRSoftware.InnoSetup'}` — **`VERIFICATO`** |
| Integrità test del revisore | `C77501FB6A0A2436` (invariato dalla stesura) — **`VERIFICATO`** |
| `C:\Sviluppo\Archivio_BackOffice` (`F1`) | `.gitignore` include `cruscotto_officina.html`; file rimosso dall'indice Git (`D  cruscotto_officina.html`), presente su disco e ignorato (`.gitignore:17`) — **`VERIFICATO`** |
| Esecuzione con doppio clic reale delle icone `.bat` | **`NON VERIFICABILE DA QUI`** (verificato il codice e i test) |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **F1 (`Archivio_BackOffice`):** `origin/main` configurato e inviato su GitHub; `cruscotto_officina.html` in `.gitignore` e tolto dal tracciamento Git (ancora da committare e pushare su `origin/main`).
  - **F2 (`02_ricostruisci_progetti.bat`):** include `Archivio_Documenti`, `Archivio_BackOffice` e `Rapportini` su `main`, senza riferimenti a `sviluppo-v0`, con supporto online GitHub e offline `.bundle`/wheelhouse invariato.
  - **F3 (`inizia_sessione.bat` / `chiudi_sessione.bat`):** `exit 25` gestito esplicitamente (`:ERR_PRECOMMIT` / `:GOV_ERR_PRECOMMIT`) prima di `[BLOCCO GOVERNANCE]`, con causa esatta (`pre-commit`) e rimedio (`python dev/controllo_commit.py --installa` e `--write`), mantenendo `PC NON PRONTO` / `NON SPEGNERE` (`GOV_OK=0`, `HAS_CRITICAL_ERR=1`). `exit 15` resta distinto su `:ERR_GOVERNANCE`.
  - **F4 (`check_ambiente.py`):** aggiunto `detect_inno_setup_version()` (fallback su `PATH`, `PROGRAMFILES(X86)`, `PROGRAMFILES`, `LOCALAPPDATA`, verificando `ISCC.exe` + `whatsnew.htm` e mantenendo prioritario il Registro Windows). Nessun falso positivo se assente; `6.7.3` rilevato su `CASA`.
  - **F5:** zero BOM e solo fine riga CRLF nei 3 `.bat`; sicurezza batch e ratchet verdi.
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** esecuzione reale con doppio clic delle icone `.bat` e dello script di ricostruzione `02_ricostruisci_progetti.bat`.

## 4. Limiti residui dichiarati
- In `dev/check_ambiente.py` restano `7` righe di margine rispetto alla baseline (`1044` / `1051`): al prossimo intervento converrà estrarre un modulo separato.
- In `02_ricostruisci_progetti.bat`, eventuali errori di clonazione su `Archivio_BackOffice` e `Rapportini` restano non fatali per l'intero script (coerente con la gestione progetti opzionali già esistente).
- In `Archivio_BackOffice`, la rimozione di `cruscotto_officina.html` dall'indice e l'aggiunta al `.gitignore` sono pronte localmente ma ancora da committare e inviare su `origin/main`.
- Impronte calcolate sui file su disco a `CASA` (fine riga locali).

## 5. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
B09C32D3FDBD2315  dev/kit_emergenza_pc/02_ricostruisci_progetti.bat
F2ED9A94F4EAD057  dev/inizia_sessione.bat
7C02060F73DEF85F  dev/chiudi_sessione.bat
9E7B796EB664C736  dev/check_ambiente.py
C77501FB6A0A2436  tests/accettazione/test_accettazione_fetta1_postazione.py
58DD041E995F5D0D  ../Archivio_BackOffice/.gitignore
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push della Fetta 1 ammesso** (dopo `AUTORIZZO` nella chat di lavoro):
  1. In **`Archivio_Documenti`**: i 4 file modificati (`02_ricostruisci_progetti.bat`, `inizia_sessione.bat`, `chiudi_sessione.bat`, `check_ambiente.py`), il test del revisore e questa ricevuta; subito dopo aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarlo con un proprio `commit + push`.
  2. In **`Archivio_BackOffice`**: committare e inviare su `origin/main` `.gitignore` e la rimozione dall'indice di `cruscotto_officina.html`.
- Modello consigliato per il passo successivo: **`Gemini Helium (High)`**.
