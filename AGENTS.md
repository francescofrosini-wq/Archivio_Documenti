# Istruzioni per Agenti e Strumenti Esterni (`AGENTS.md`)

Questo repository segue regole rigorose di qualità, sicurezza e doppio controllo indipendente valide per qualsiasi assistente o strumento (Gemini/Antigravity, Claude, ChatGPT, Codex o altri agenti).

## Documenti da leggere prima di agire
1. **[GEMINI.md](GEMINI.md)** — contratto locale del progetto (stack, porte, regole di dominio, separazione dati/codice, *Poka-Yoke*).
2. **[docs/governance/GLOBAL_GEMINI.md](docs/governance/GLOBAL_GEMINI.md)** — **Tabella comandi unica**, regole di sessione (`APRI SESSIONE` / `CHIUDI SESSIONE`), ruolo **`RUOLO REVISORE`** e flusso test.
3. **[docs/governance/regole_sviluppo_standard.md](docs/governance/regole_sviluppo_standard.md)** — tabella unica modelli, `--dry-run` di default, gate quote, ratchet righe e qualità.
4. **[docs/governance/flusso_rilascio_e_sessioni.md](docs/governance/flusso_rilascio_e_sessioni.md)** — procedure complete di rilascio, sessioni, pre-controllo interno `COM-21` e verifica esterna.
5. **[docs/governance/piano_b.md](docs/governance/piano_b.md)** — cosa fare se la piattaforma non consente di cambiare modello per il revisore.
6. **[STATO_CORRENTE.md](STATO_CORRENTE.md)** — lavagna operativa corrente (memo informativo da verificare sempre contro `git` e test reali).

## Regole essenziali
- **Sola diagnosi finché non arriva `AUTORIZZO`:** nessuna modifica o creazione file senza `AUTORIZZO` esatto su una riga dedicata (e mai dentro un messaggio che termina con `SEGUE`).
- **Comandi solo in MAIUSCOLO da soli su una riga:** `AUTORIZZO`, `SALTA QUOTE <azione>`, `ACCETTO AUDIT RIDOTTO <lotto>`, `APRI SESSIONE`, `CHIUDI SESSIONE`, `SEGUE`, `FINE`, `STOP`, `RUOLO REVISORE`.
- **Revisore esterno (`RUOLO REVISORE`):** chi verifica non tocca codice applicativo né Git; può scrivere solo in `tests/accettazione/` e `docs/revisioni/` (con `AUTORIZZO`) e inizia ogni risposta con `Ruolo: REVISORE`.
- **Verifiche reali:** non dichiarare mai risultati senza aver rieseguito al momento `pytest -q`, `ruff check .` e i controlli richiesti.
