# Flusso di Rilascio, Note, Sessioni e Doppio Controllo

> **Ambito:** procedure operative richiamate quando si pianifica una nuova versione, si apre/chiude la giornata di lavoro o si prepara un rilascio principale. Per le regole inviolabili quotidiane vedi `GEMINI.md` e [regole_sviluppo_standard.md](regole_sviluppo_standard.md).

---

## 1. Flusso Standard Punto-per-Punto (Nuova Versione o Ciclo di Migliorie)

0. **Tagliando Note (tra versioni e almeno 1 volta al mese):**
   - Revisionare tutte le voci di `docs/idee_e_promemoria.md` aggiornando:
     - `Stato`: `IN_SOSPESO` | `PREDISPOSTA` | `DA_AGGIORNARE` | `IN_SVILUPPO` | `COMPLETATA` | `RIMANDATA` | `SCARTATA`
     - `Predisposizione`, `Target`, `Impatto / Rischio` (`🟢 BASSO` | `🟡 MEDIO` | `🔴 ALTO / INCOMPATIBILE`).
   - Rigenerare il cruscotto di officina (`dev/cruscotto_note.py` → `dev/cruscotto_note.html`) e verificare incongruenze o scostamenti rispetto a `docs/obiettivi_progetto.json`.
   - Ogni voce **`🔴 ALTO / INCOMPATIBILE`** o **`DA_AGGIORNARE`** va valutata preventivamente (predisposizione "tubi vuoti", isolamento o scarto) prima di scrivere codice.
1. **Scaletta concordata:** definire insieme l'elenco ordinato dei punti da analizzare (includendo le predisposizioni emerse dal Tagliando Note).
2. **Analisi un punto alla volta (sola-diagnosi):** per ogni punto esporre *Stato attuale → Proposte di miglioramento → Domande mirate* fino alla **quadratura definitiva** prima di passare al successivo.
3. **Check Specchio pre-Specifica (tracciabilità 1-a-1):** prima di chiedere `AUTORIZZO` su una nuova specifica/coda, mostrare una tabella compatta **Cosa hai segnalato → Come l'ho interpretato & soluzione → Dove va (`ID` / backlog) → Eventuali punti aperti**, verificando che nulla sia andato perso o frainteso.
4. **Specifica & Coda:** consolidare le decisioni in `docs/specifica_vX.Y.Z.md` e trasformarle in task tracciati in `CODA_LAVORI.md` (`ID`, `Versione`, `File/Modulo`, `Descrizione`, `Dipendenze`, `Stato`: `IN_CODA` | `APPROVATO` | `FATTO` | `RIFIUTATO`). Aggiornare il cruscotto note.
5. **Branch, Backup & Sviluppo solo dopo `AUTORIZZO` monouso:** aprire il branch dedicato, creare i backup/checkpoint, sviluppare in piccoli blocchi e validare ogni blocco con test automatici locali.

---

## 2. Chiusura Release (Checklist Sintetica)

1. Test automatici `pytest` 100% verdi (inclusi guardiani form a11y e batch safety).
2. `Ruff` pulito e controllo sintassi JS (`node --check`).
3. Audit dipendenze (`pip-audit` + verifica licenze `pip-licenses`, zero GPL/AGPL) con eventuale classificazione VEX delle CVE aperte.
4. Verifica che nessuna libreria importata direttamente manchi in `requirements.txt`.
5. Rigenerazione file automatici: `docs/mappa_moduli.md` (`dev/verifica_moduli.py`) e `dev/cruscotto_note.html` (`dev/cruscotto_note.py`).
6. Aggiornamento `CHANGELOG.md` (italiano chiaro), `backend/version.py` (unico punto versione) e verbale collaudi reali in `docs/piano_collaudo_reale.md`.
7. **Doppio Controllo (Sez. 4)** prima dei rilasci principali.
8. Commit pulito, **tag Git** (`vX.Y.Z`) e push su remoto; aggiornamento `STATO_CORRENTE.md`.

---

## 3. Routine Apertura e Chiusura Sessione

- **Prima apertura del giorno (`apri sessione`):**
  1. Allineare Git (branch e pull) e verificare ambiente/postazione speculare (`dev/check_ambiente.py --verifica`, incluso il controllo SHA-256 in sola lettura tra `docs/governance/GLOBAL_GEMINI.md` e `%USERPROFILE%\.gemini\GEMINI.md`).
  2. Leggere `STATO_CORRENTE.md` e presentare riepilogo breve.
  3. Mostrare un **Promemoria Obiettivo del Giorno** confrontato con la tabella di marcia del progetto (in `Archivio_Documenti`: riferimento `COM-07` in `docs/idee_e_promemoria.md`).
- **Pausa (`pausa`):** aggiornare `STATO_CORRENTE.md` (eccezione consentita) lasciando pulito il punto di ripresa.
- **Chiusura serale (`chiudi sessione`):**
  1. Verificare stato Git, test e backup; eseguire push su GitHub solo dopo esito positivo e conferma.
  2. Aggiornare `STATO_CORRENTE.md`.
  3. Chiedere sempre se l'utente desidera affidare un **lavoro notturno di ricerca/approfondimento** (rigorosamente sola lettura / zero modifiche ai file di progetto, salvo esplicito `AUTORIZZO`).

---

## 4. Principio del Doppio Controllo (Occhio Esterno)

Regola: **chi costruisce ≠ chi controlla.**
1. **Livello 1 — Audit automatico indipendente (prima di ogni rilascio principale `v0.2.0`, `v0.3.0`, ..., `v1.0.0`):** affiancare a test automatici, `Ruff`, `pip-audit` e collaudo reale una revisione *Avvocato del Diavolo* eseguita da un **subagent indipendente in contesto fresco** (in `Archivio_Documenti`: `COM-21`).
2. **Livello 2 — Audit umano esterno (prima di Beta esterna e vendita):** revisione tecnica/sicurezza (Senior Developer/Security) + verifica contrattuale/privacy (Avvocato IT).
3. **Livello 3 — Collaudo sul campo:** test reali utente / aziende pilota con verbale tracciato.
