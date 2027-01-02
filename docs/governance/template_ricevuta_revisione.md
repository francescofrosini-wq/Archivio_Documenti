# Ricevuta di Revisione — <Titolo / Blocco>

- **Data/ora:** YYYY-MM-DD HH:MM (PC `<NOME_PC>`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello `<Modello Revisore>`
- **Branch / base:** `<branch>` (su commit `<hash>`)
- **Esito:** 🟢 **VERDE** | 🟡 **CON RISERVE** | 🔴 **ROSSO** *(se superata da un nuovo giro, marcare qui `SOSPESA` senza cancellare il file)*

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa) | `<esito>` — **`VERIFICATO`** / **`NON VERIFICATO`** / **`NON VERIFICABILE DA QUI`** |
| `tests/accettazione/` | `<esito>` — **`VERIFICATO`** |
| `ruff check .` | `<esito>` — **`VERIFICATO`** |
| Verifica su disco dei file toccati | `<esito>` — **`VERIFICATO`** |

## 2. Esito per criteri d'ufficio
- **VERIFICATO:** `<elenco criteri soddisfatti>`
- **NON VERIFICATO:** `<eventuali criteri non soddisfatti o da rifare>`
- **NON VERIFICABILE DA QUI:** `<eventuali aspetti non testabili in questo ambiente>`

## 3. Limiti residui dichiarati
- `<eventuali limiti noti, assunzioni o condizioni>`

## 4. Impronte dei file revisionati (SHA-256 LF, primi 16 caratteri)
Generare sempre le righe con `python dev/verifica_ricevuta.py --impronta <file> [<file> ...]` (richiede `dev/verifica_ricevuta_parser.py` nella stessa cartella `dev/`, copia congiunta; calcolo normalizzato `LF`, identico a `--staged` e `--tutti`), così da evitare scarti dovuti al fine riga Windows `CRLF`.
```text
<SHA256_16>  <percorso/file>
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

## 5. Via libera
- `<Via libera o condizioni esplicite per commit / merge>`
- Modello consigliato per il passo successivo: **`<Livello>`**
