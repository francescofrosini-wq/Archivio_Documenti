# Ricevuta di Revisione — Fetta 2 (`Kit_Postazione` essenziale, SHA-256 lockfile, sync regole/librerie) + ri-verifica C1

- **Data/ora:** 2027-01-01 21:36 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **Gemini Helium (XHigh)**
- **Branch / base:** `feat/sync-cifrato`, modifiche locali non committate sopra `05ed53b` (+ nuovo repo `C:\Sviluppo\Kit_Postazione` branch `main`, commit iniziale da creare)
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_ruolo_e_ricevute_2027-01-02.md` per modifica di `dev/controllo_commit.py`; parte `Kit_Postazione` invariata fino al riallineamento)*

---

## 1. Flusso seguito
1. Criteri d'ufficio **K1–K5** concordati con l'utente (`K4`: impronte SHA-256 incluse subito; avvio da `Kit_Postazione` + `Archivio_Documenti`).
2. Test rossi del revisore scritti in `tests/accettazione/test_accettazione_fetta2_postazione.py` (`88AA8007AFE6BACB`, `395` righe): primo giro `21 failed, 1 passed, 1 skipped`.
3. Prima verifica `XHigh`: `Archivio_Documenti` verde (`22 passed, 1 skipped`), ma individuato blocco reale in `C:\Sviluppo\Kit_Postazione` (`dev/controllo_commit.py` falliva su `ruff` per assenza `ruff.toml` e su `segreti` per assenza `dev/check_ambiente.py`).
4. Correzione nella chat di lavoro: aggiunti `ruff.toml` condiviso e `dev/controllo_segreti.py` autonomo (fail-closed) con fallback in `dev/controllo_commit.py`, riallineato in entrambi i repo.
5. Seconda verifica `XHigh` completa (inclusa ri-verifica **C1 + C1b** per nuova impronta di `dev/controllo_commit.py`) → questa ricevuta.

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (`Archivio_Documenti`, sandbox) | `1 failed, 445 passed, 1 skipped, 1 warning in 46.45s` (unico rosso noto `sh.exe` `0xC0000022` in sandbox su `test_git_rispetta_esito_pre_commit`) — **`VERIFICATO`** |
| `C1 + C1b + Fetta 2` (fuori sandbox, inclusi 3 test Git `sh.exe`) | **`75 passed, 1 skipped in 3.34s`** (**446/446 verdi**, `K3g` skipped solo per permesso symlink Windows) — **`VERIFICATO`** |
| `ruff check .` (`Archivio_Documenti`) | `All checks passed!` — **`VERIFICATO`** |
| `dev/controllo_segreti.py` (`Archivio_Documenti`) | `[OK]` nessun segreto/file sensibile — **`VERIFICATO`** |
| `dev/controllo_commit.py` in `C:\Sviluppo\Kit_Postazione` | **`3/3 [OK]` (`KIT_RC=0`)**: `9 passed, 1 skipped in 1.44s` + `ruff` pulito + `anti-segreti [OK]` — **`VERIFICATO`** |
| `distribuisci_kit.py --dest C:\Sviluppo\Archivio_Documenti` (`--dry-run`) | **`12/12 [OK] Gia' allineato`** (`exit 0`) — **`VERIFICATO`** |
| `pip install --require-hashes --no-deps --dry-run` (entrambi i lockfile) | `exit 0`, zero flag sospetti (`index-url`/`trusted-host`/`git+`/ecc.) — **`VERIFICATO`** |
| `pip-audit -r requirements.lock.txt` | parse OK; unica CVE nota già tracciata: `pillow 13.0.0` (`CVE-2026-137940`) — **`VERIFICATO`** |
| `dev/sincronizza_librerie.py` (`--dry-run` sulla `.venv` reale) | `67` pacchetti validati con SHA-256; rilevato orfano `filelock 4.7.0` (`Required-by:` vuoto) — **`VERIFICATO`** |
| Ratchet righe (`<= 400` nuovi moduli; `check_ambiente.py` invariato) | `controllo_commit.py`: `140`, `controllo_segreti.py`: `133`, `sincronizza_regole.py`: `251`, `sincronizza_librerie.py`: `321`; `check_ambiente.py` invariato (`9E7B796EB664C736`) — **`VERIFICATO`** |
| Integrità test del revisore | `C1`: `5A75B2F35577E780`, `C1b`: `5062AB5E49347D03`, `Fetta 2`: `88AA8007AFE6BACB` (tutti invariati) — **`VERIFICATO`** |
| Esecuzione reale `sincronizza_librerie.py --write` e attivazione pre-commit in `Kit_Postazione` | **`NON VERIFICABILE DA QUI`** (revisore sola lettura su `.venv` e config Git) |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **K1/K2 (`Kit_Postazione`):** remote `origin` → `Kit_Postazione.git`, `12/12` file comuni allineati ad `Archivio_Documenti` (zero dati aziendali o codice app), `distribuisci_kit.py` (`--dry-run` default / `--write`, `.bak` byte-esatto, anti-downgrade, `is_symlink()`), pre-commit `3/3 [OK]`.
  - **K3 (`dev/sincronizza_regole.py`):** `--dry-run` default, anti-downgrade `Governance-Version`, normalizzazione `LF`/`BOM`, rifiuto `symlink`, `.bak` byte-esatto, scrittura atomica `LF` + verifica hash finale.
  - **K4 (`dev/sincronizza_librerie.py` + lockfile SHA-256):** impronte reali `--hash=sha256:...` su `requirements.lock.txt` e `dev/requirements-dev.lock.txt`, `--verifica-hash`, `--dry-run` segnala extra/mancanti/divergenti senza mutare `.venv`, `--write` rimuove extra proteggendo `pip`/`setuptools`/`wheel` e usa `--require-hashes`, fail-closed su lockfile senza hash; `chiudi_sessione.bat` non riscrive lockfile/regole.
  - **K5 + ri-verifica C1:** tutti i nuovi script/test ≤ `400` righe; `dev/controllo_commit.py` mantiene fail-closed (usa `check_ambiente.py` → `controllo_segreti.py` → `FileNotFoundError`) e supera tutti i test `C1 + C1b`.
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** rimozione reale di `filelock 4.7.0` (`--write`); symlink test `K3g` su Windows senza privilegio symlink (`is_symlink()` verificato staticamente); primo commit reale in `Kit_Postazione` con hook attivo.

## 4. Limiti residui dichiarati
- **`filelock 4.7.0` orfano** in `.venv` (`Archivio_Documenti`): rimovibile con `python dev/sincronizza_librerie.py --write` nella chat di lavoro (o lasciato fino alla prossima pulizia).
- **Classificazione VEX di `CVE-2026-137940` (`pillow==13.0.0`):** ancora da classificare formalmente prima del prossimo rilascio prodotto.
- `dev/check_ambiente.py --aggiorna-lock` (non modificato per evitare di sforare la baseline `1051` righe) genererebbe ancora lockfile senza `--hash=sha256:`: non invocarlo senza poi rigenerare gli hash.
- Osservazioni minori `XHigh`: `extract_governance_version` in `sincronizza_regole.py` e `distribuisci_kit.py` scansiona l'intero file (anziché solo l'intestazione fuori dai code block); `sincronizza_librerie.py` esegue `uninstall` prima di `install --require-hashes`; `is_symlink()` verifica il file bersaglio ma non eventuali cartelle padre.
- `ruff.toml` ha impronta byte diversa tra `Archivio_Documenti` (`CRLF`, `C7A6D2B9ABFE7E2F`) e `Kit_Postazione` (`LF`, `FEF527CF6F6E96C6`), ma hash `LF` identico (`distribuisci_kit.py` → `[OK] Gia' allineato`).

## 5. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
# Archivio_Documenti
BF22B5055FE0378D  dev/controllo_commit.py
F6F2A72902D4AD7F  dev/controllo_segreti.py
28D51F742979AB93  dev/sincronizza_regole.py
F9F09791D46D7624  dev/sincronizza_librerie.py
C0BA9F5E086E6F40  requirements.lock.txt
F6BB8D25CD052D3E  dev/requirements-dev.lock.txt
C7A6D2B9ABFE7E2F  ruff.toml
60042F8CE903286D  .githooks/pre-commit
88AA8007AFE6BACB  tests/accettazione/test_accettazione_fetta2_postazione.py
5A75B2F35577E780  tests/accettazione/test_accettazione_c1_controllo_commit.py
5062AB5E49347D03  tests/accettazione/test_accettazione_c1b_correzioni.py

# C:\Sviluppo\Kit_Postazione
8688DE1A16E3936E  dev/distribuisci_kit.py
66193CEBF5E9FA6B  tests/test_kit_postazione.py
BF22B5055FE0378D  dev/controllo_commit.py
F6F2A72902D4AD7F  dev/controllo_segreti.py
28D51F742979AB93  dev/sincronizza_regole.py
F9F09791D46D7624  dev/sincronizza_librerie.py
FEF527CF6F6E96C6  ruff.toml
60042F8CE903286D  .githooks/pre-commit
999AB65792EA8DD6  .gitattributes
443E5CF20381ADA3  .gitignore
15C5C87F1EFC9F54  README.md
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push ammesso** (dopo `AUTORIZZO` nella chat di lavoro):
  1. **`Archivio_Documenti`**: `dev/controllo_commit.py`, `dev/controllo_segreti.py`, `dev/sincronizza_regole.py`, `dev/sincronizza_librerie.py`, `requirements.lock.txt`, `dev/requirements-dev.lock.txt`, `tests/accettazione/test_accettazione_fetta2_postazione.py`, questa ricevuta e `ricevuta_C1_controllo_commit_2027-01-01.md` (marcata `SOSPESA`); subito dopo aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) e salvarlo con un proprio `commit + push`.
  2. **`C:\Sviluppo\Kit_Postazione`**: commit iniziale + `push -u origin main` (e facoltativamente attivare il pre-commit con `python dev/controllo_commit.py --installa --write`).
- Modello consigliato per il passo successivo: **`Gemini Helium (High)`** per il commit e per riprendere le attività prodotto (`MIG-24/25/26`, tappa **`T1a-v0.1.1`** del `2027-01-08`).
