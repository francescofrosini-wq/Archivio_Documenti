# Ricevuta di Revisione — Blocco R1 micro (cambio postazione senza sorprese)

- **Data/ora:** 2027-01-01 18:10 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **Claude Opus (High)**
- **Branch / base:** `feat/sync-cifrato`, modifiche locali non committate sopra `7d9020b`
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_ruolo_e_ricevute_2027-01-02.md` per modifica di `GLOBAL_GEMINI.md` e `regole_sviluppo_standard.md`)*

---

## 1. Flusso seguito
1. Problema trovato dal revisore nel codice: con modifiche locali non salvate `dev/inizia_sessione.bat` non scaricava il lavoro dell'altro PC ma stampava comunque "PC ALLINEATO E PRONTO"; causa tipica: `STATO_CORRENTE.md` lasciato "pendente" dopo ogni commit + push per regola.
2. Decisione utente: strada A (kit postazione unico per tutti i progetti) con questo micro-fix subito.
3. Test del revisore `tests/accettazione/test_accettazione_r1_micro_postazione.py`: primo giro 9 controlli (8 rossi / 1 verde) → verdi dopo le modifiche di Gemini.
4. Verifica a mano del revisore: 🔴 — `dev/chiudi_sessione.bat` riscriveva file tracciati da Git (`dev/ambiente_versioni.json` con data/ora, lockfile, registro tempi) prima del controllo finale, quindi avrebbe detto sempre "NON SPEGNERE" (giro infinito). Aggiunti 2 controlli (`M2c`, `M2d`): 2 rossi → verdi dopo la correzione di Gemini.
5. Verifica finale su disco (questa ricevuta).

## 2. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa) | `360 passed, 1 warning` — **`VERIFICATO`** |
| `tests/accettazione/` + ratchet righe + sicurezza batch | `134 passed` — **`VERIFICATO`** |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| Test del revisore non modificato dopo l'ultima stesura | impronta `946BD7CDEA9F99CC` — **`VERIFICATO`** |
| `.agents/` invariato rispetto a `7d9020b` | `git diff --quiet` exit `0` — **`VERIFICATO`** |
| Lettura del codice di `chiudi_sessione.bat` | "PUOI SPEGNERE" raggiungibile solo con gate verdi + nessun file non salvato + nessun commit non inviato; upstream assente o errore Git → "NON SPEGNERE" — **`VERIFICATO`** |
| Comandi rimasti nella chiusura | `backup_cassaforte.py --serale` scrive fuori dal repo (legge `dev/kit_emergenza_pc`); `verifica_moduli.py --with-audit` in prova a secco — **`VERIFICATO`** |
| Esecuzione reale delle icone con doppio clic | **`NON VERIFICABILE DA QUI`** (verificato il codice, non l'esecuzione) |

## 3. Esito per criteri d'ufficio
- **VERIFICATO:**
  - **M1.** Arrivo con modifiche locali non salvate → "PC NON PRONTO" (mai "PRONTO"); l'uscita di errore mostra "PC NON PRONTO".
  - **M2.** Partenza: controlla file non salvati (`git status --porcelain`) e commit non inviati (`@{u}`); esito "PUOI SPEGNERE" / "NON SPEGNERE".
  - **M2bis.** La chiusura non scrive più file tracciati da Git (niente `--snapshot`/`--aggiorna-lock`, niente `report_tempi_risorse.py`, niente `--write`); la regola §2.3 non li elenca più e dice che fotografia versioni e lockfile si aggiornano solo con comando esplicito e `AUTORIZZO`; il registro tempi lo lancia la chat di lavoro prima del commit finale.
  - **M3.** Dopo ogni commit + push la lavagna `STATO_CORRENTE.md` si aggiorna (con `AUTORIZZO`) e si salva subito con un proprio commit + push; nessun documento la lascia "pendente". `Governance-Version` `2027-01-01.5`.
- **NON VERIFICATO:** nessuno.
- **NON VERIFICABILE DA QUI:** comportamento reale delle icone al doppio clic; copia di `GLOBAL_GEMINI.md` `v2027-01-01.5` in `~/.gemini/GEMINI.md`.

## 4. Limiti residui dichiarati
- La chiusura lancia ancora, se presente, `Archivio_BackOffice/ui/genera_cruscotto.py`, che potrebbe modificare file tracciati nel repository BackOffice (**`NON VERIFICABILE DA QUI`**): da risolvere nel kit postazione.
- Esiste già `dev/kit_emergenza_pc` (installazione software, ricostruzione progetti, backup emergenza): da riusare nella progettazione del kit postazione, non da duplicare.
- Restano fuori da questo micro-fix (previsti nel kit): librerie identiche all'elenco con rimozione degli extra, copia automatica delle regole globali, falso allarme Inno Setup, impronte dei pacchetti.
- Prima esecuzione reale delle icone: controllare che i messaggi siano quelli attesi ("PC NON PRONTO", "PUOI SPEGNERE", "NON SPEGNERE").
- Impronte calcolate sui file su disco a `CASA` (fine riga locali); `STATO_CORRENTE.md` escluso.

## 5. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
F527D0C1A52B3C90  dev/inizia_sessione.bat
3E7627C58828589F  dev/chiudi_sessione.bat
1C12DDC41CCE3B68  docs/governance/GLOBAL_GEMINI.md
2073FDF29ED61CCF  docs/governance/regole_sviluppo_standard.md
A8DF716536B7CE5A  docs/governance/flusso_rilascio_e_sessioni.md
946BD7CDEA9F99CC  tests/accettazione/test_accettazione_r1_micro_postazione.py
```
Se una di queste impronte cambia prima del commit, questa ricevuta non vale più e va marcata `SOSPESA`.

## 6. Via libera
- ✅ **Commit + push del micro-fix R1 ammesso** (dopo `AUTORIZZO` nella chat di lavoro), includendo i 6 file sopra, questa ricevuta e `STATO_CORRENTE.md`; subito dopo, aggiornamento della lavagna con un proprio commit + push (nuova regola M3).
- **Dopo il commit:** copiare `docs/governance/GLOBAL_GEMINI.md` `v2027-01-01.5` in `~/.gemini/GEMINI.md` su `CASA` (ordine sicuro `--verifica` → `.bak` → `AUTORIZZO` → copia → `--verifica` exit `0`); su `UFFICIO` al prossimo cambio PC.
- Modello consigliato per il passo successivo: **`High`** per la progettazione del kit postazione (criteri d'ufficio con il revisore prima di qualsiasi codice).
