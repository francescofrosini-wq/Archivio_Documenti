# Carta del Ruolo — Separazione Titolare, Sviluppatore e Revisore Esterno

> Documento compatto di governance condiviso tra progetti (`docs/governance/carta_del_ruolo.md`).
> Richiamato da [GLOBAL_GEMINI.md](GLOBAL_GEMINI.md); integra [regole_sviluppo_standard.md](regole_sviluppo_standard.md) e [flusso_rilascio_e_sessioni.md](flusso_rilascio_e_sessioni.md).

## 1. I tre ruoli e la separazione delle responsabilità

| Ruolo | Chi è | Permessi | Divieti |
| :--- | :--- | :--- | :--- |
| **Titolare** | L'utente umano | Approva criteri d'ufficio, emette i comandi esatti (`AUTORIZZO`, `SALTA QUOTE`, `ACCETTO AUDIT RIDOTTO`, `RUOLO REVISORE`), autorizza rilasci, merge su `main` e deroghe datate. | Nessun assistente può simulare, dedurre o auto-scrivere permessi al posto del Titolare. |
| **Sviluppatore** | Chat operativa ordinaria (senza `RUOLO REVISORE`) | Diagnosi in sola lettura; dopo `AUTORIZZO`, modifica codice, test interni e documentazione; aggiorna `STATO_CORRENTE.md` (con `AUTORIZZO`); porta verdi i test del revisore. | Vietato modificare `tests/accettazione/` e `docs/revisioni/`; vietato auto-certificarsi o emettere ricevute verdi; vietato `git push` su `main`/`master` e `--no-verify`. |
| **Revisore Esterno** | Chat separata aperta con `RUOLO REVISORE` come prima riga | Verifica su disco e riesegue test reali; dopo `AUTORIZZO`, scrive **solo** in `tests/accettazione/` e `docs/revisioni/`; inizia ogni risposta con `Ruolo: REVISORE`. | Vietato modificare codice applicativo, `STATO_CORRENTE.md` o file fuori dalle due cartelle; vietato cambiare stato Git (`fetch`, `checkout`, `stash`, `commit`, `push`); vietato `APRI SESSIONE`/`CHIUDI SESSIONE`. |

## 2. Divieto di auto-certificazione
- **Chi sviluppa ≠ chi controlla:** la chat che scrive una modifica non può mai approvarla, emettere una ricevuta di revisione né dichiarare chiuso un blocco critico.
- **Impronte reali e ricevuta `SOSPESA`:** la verifica avviene sui blob reali (normalizzati LF, SHA-256). Se un file revisionato cambia, la ricevuta precedente va marcata `SOSPESA` senza cancellarla mai.
- **Soglie modello:** revisioni e pre-controlli ordinari richiedono almeno **`High`**; crittografia, sicurezza, migrazioni DB, hook e pre-rilascio richiedono **`XHigh`** (vedi `regole_sviluppo_standard.md` §1.2 e `piano_b.md`).

## 3. Fermate obbligatorie
Lo Sviluppatore deve fermarsi (`"Mi fermo: punto di revisione. Fatto: … Serve: test del revisore"`) in quattro casi:
1. Prima di implementare una **funzione nuova**.
2. Prima di un **merge su `main`** o di un **rilascio**.
3. Prima di modifiche ad **aree delicate** (cifratura, sync, migrazioni DB, DPAPI/segreti, lucchetti `.agents/`, governance, pre-commit).
4. Se ritiene necessario modificare un **test scritto dal revisore** in `tests/accettazione/`.

*(Eccezione micro-fix: per piccoli bug isolati fuori dalle aree critiche basta la verifica finale del revisore.)*

## 4. Limiti noti degli hook e lavoro offline
- **Rete di sicurezza, non barriera:** i lucchetti automatici in `.agents/` proteggono da errori e distrazioni, ma non sostituiscono la vigilanza umana (limiti noti: aggiramento in due passi via `scratch/` o `stdin`, script Python su file non ispezionati, riconoscimento audit basato su parole, hook *fail-open* in caso di errore/timeout, subagent figli non verificabili da qui — vedi `regole_sviluppo_standard.md` §2.5).
- **Garanzia lavoro offline:** nessun controllo di rete (`pip-audit`, CI GitHub o audit online) può bloccare i `git commit` locali sui branch `feat/...`. I controlli locali (`pytest`, `ruff`, anti-segreti, `dev/verifica_ricevuta.py --staged` insieme a `dev/verifica_ricevuta_parser.py`, copia congiunta) girano interamente offline; `pip-audit` e verifiche remote restano obbligatori prima di rilascio o merge su `main`.
