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
4. **Specifica & Coda:** consolidare le decisioni in `docs/specifiche/specifica_vX.Y.Z.md` e trasformarle in task tracciati in `CODA_LAVORI.md` (`ID`, `Versione`, `File/Modulo`, `Descrizione`, `Dipendenze`, `Stato`: `IN_CODA` | `APPROVATO` | `FATTO` | `RIFIUTATO`). Aggiornare il cruscotto note.
5. **Branch, Backup & Sviluppo solo dopo `AUTORIZZO` monouso:** aprire il branch dedicato, creare i backup/checkpoint, sviluppare in piccoli blocchi e validare ogni blocco con test automatici locali.

---

## 2. Chiusura Release (Checklist Sintetica)

1. Test automatici `pytest` 100% verdi (inclusi guardiani form a11y e batch safety).
2. `Ruff` pulito e controllo sintassi JS (`node --check`, opzionale solo dev — zero dipendenze Node.js a runtime).
3. Audit dipendenze (`pip-audit` + verifica licenze `pip-licenses`, zero GPL/AGPL) con eventuale classificazione VEX delle CVE aperte.
4. Verifica che nessuna libreria importata direttamente manchi in `requirements.txt`.
5. Rigenerazione file automatici: `docs/mappa_moduli.md` (`dev/verifica_moduli.py`) e `dev/cruscotto_note.html` (`dev/cruscotto_note.py`).
6. Aggiornamento `CHANGELOG.md` (italiano chiaro), `backend/version.py` (unico punto versione) e verbale collaudi reali in `docs/collaudi/piano_collaudo_reale.md`.
7. **Doppio Controllo (Sez. 4)** prima dei rilasci principali.
8. Commit pulito, **tag Git** (`vX.Y.Z`) e push su remoto; aggiornamento `STATO_CORRENTE.md`.

---

## 3. Routine Apertura e Chiusura Sessione

- **Prima apertura del giorno (`apri sessione` / `ripartiamo` — escluse domande scollegate):**
  1. Rilevare automaticamente il PC reale (`$env:COMPUTERNAME`) e confrontarlo con il riquadro **`Passaggio PC`** di `STATO_CORRENTE.md`.
     - **Stesso PC:** proseguire normalmente senza lunghe liste di riallineamento.
     - **PC diverso:** eseguire `git fetch`/verifica branch + `python dev/check_ambiente.py --verifica` (exit code `15` se `GLOBAL_GEMINI.md` diverge, manca, è più recente in locale o è illeggibile rispetto a `%USERPROFILE%\.gemini\GEMINI.md`; hash SHA-256 normalizzato `LF` con controllo anti-downgrade `Governance-Version`). Se serve aggiornare `~/.gemini/GEMINI.md`, seguire sempre l'ordine sicuro: **`--verifica` (anti-downgrade) → backup `.bak` → `AUTORIZZO` → copia → nuovo `--verifica` (`exit 0`)**. Mostrare subito la mini-lista esatta delle azioni extra annotate dall'altro PC.
  2. Leggere `STATO_CORRENTE.md` e controllare in silenzio `CRUSCOTTO_GLOBALE.md` (avviso di **2 righe** solo per ritardi, bozze o blocchi).
  3. **Controllo quote (`DEV-10`):** chiedere stato/screenshot quote (**settimanale + 5h + crediti**) aggiornando **solo `STATO_CORRENTE.md`** (unica fonte viva; oltre `6h` sulla fascia 5h o `24h` sulla settimanale, o senza `HH:MM`, il valore è `SCONOSCIUTO` e blocca task pesanti). Unica deroga riservata all'utente: **`SALTA QUOTE <singolo ID/azione>`**.
  4. Mostrare un **Promemoria Obiettivo del Giorno** confrontato con la tabella di marcia del progetto (in `Archivio_Documenti`: riferimento `COM-07` in `docs/idee_e_promemoria.md`).
- **Pausa (`pausa`):** aggiornare `STATO_CORRENTE.md` (eccezione consentita) lasciando pulito il punto di ripresa e il riquadro **`Passaggio PC`**.
- **Chiusura serale (`chiudi sessione`):**
  1. Verificare stato Git, test (`pytest`), `Ruff`, controllo anti-segreti, backup e `python dev/check_ambiente.py --verifica` (tutti eseguiti e propagati anche da `dev/chiudi_sessione.bat`); eseguire push su GitHub solo dopo esito positivo e **`AUTORIZZO`** esplicito.
  2. Aggiornare `STATO_CORRENTE.md` compilando sempre il riquadro **`Passaggio PC`**: ultimo PC (`$env:COMPUTERNAME`), branch/commit esatto + stato push, e **azioni locali fuori da Git** da fare sull'altro PC (o *"Nessuna"*).
  3. **Ricerche notturne (`DEV-10`):** (a) verificare le righe `IN_CODA` in `docs/coda_ricerche.md` o chiedere se ci sono nuovi temi; (b) chiedere **screenshot quote** (settimanale + 5h + crediti; unica deroga utente: **`SALTA QUOTE <singolo ID/azione>`**, che non supera `🔴 ROSSO`); (c) valutare se restano nel margine settimanale; (d) attendere **`AUTORIZZO <ID>`** (o diniego esplicito) prima di avviare qualsiasi ricerca (100% sola lettura).

---

## 4. Principio del Doppio Controllo (Occhio Esterno — `COM-21`)

Regola: **chi costruisce ≠ chi controlla.**
1. **Livello 1 — Audit automatico indipendente (prima di ogni rilascio principale `v0.2.0`, `v0.3.0`, ..., `v1.0.0`, merge ad alto impatto o modifiche su aree critiche):** revisione *Avvocato del Diavolo* eseguita da un **subagent indipendente in contesto fresco e sola-lettura**, lavorando su **diff mirato + file modificati**. Facoltativa sui micro-fix isolati già coperti da test verdi.
   - **Gate modello & pre-volo obbligatorio:** livello minimo preso **solo** dalla tabella unica in [regole_sviluppo_standard.md](regole_sviluppo_standard.md) Sez. `1.2` (`XHigh` per crittografia/migrazioni/pre-rilascio/sicurezza; `High` per audit ordinari). Prima di invocare il subagent stampare **`Modello chat: X | Model invocato: Z | Minimo: Y | Esito: OK / BLOCCO`**. Vietato partire sotto soglia con **qualsiasi** `Model` (`inherit`, `flash`, `flash_lite`, `pro`), subagent figli, `run_workflow` o `swarm` (unica deroga esplicita dell'utente: **`ACCETTO AUDIT RIDOTTO <audit/lotto>`**, da dichiarare nel report).
   - **Audit a lotti (anti-troncamento):** sopra **`~10 file` o `~1.000 righe`** di diff, dividere l'audit in **lotti piccoli** (es. *A: Crypto/Transport/State*, *B: API/Upload/DPAPI*, *C: UI/Script/Test*) con lettura **integrale** di ogni file via `read_file`. I file **`> 40 KB`** vanno letti per intervalli di righe contigui (`StartLine`/`EndLine`, mai `ByteOffset`).
   - **Ricevuta di copertura obbligatoria + verifica meccanica:** in cima a ogni report `COM-21` dichiarare `Commit/hash diff`, `Modello effettivo`, `Eventuale deroga`, `File letti interi`, `File troncati/parziali`, `File del diff NON letti`. Dopo ogni audit eseguire **`python dev/verifica_audit_subagent.py <path-transcript_full.jsonl> --min-model <high|xhigh> --git-diff-base <ref>`** (include anche staged/unstaged/untracked, oppure `--expected-files`): verifica modello su **tutti** gli eventi `PLANNER_RESPONSE` (inclusi figli e nipoti, fail-closed), JSON corrotto, correlazione `call_id` e copertura contigua `1..T` su `read_file` marcando **`VALIDO`** / **`INVALIDO`**. *(Se la sandbox isola il log del subagent con `PermissionError`, eseguirlo dal terminale PowerShell esterno e registrare l'esito.)*
   - **Formato e limite giri:** semaforo obbligatorio **`🔴 CRITICO`** (blocca rilascio) / **`🟡 MEDIO`** (da risolvere o pianificare con scadenza) / **`🟢 BASSO`**; ogni rilievo deve citare **file + riga + scenario concreto di rottura**. **Massimo 1 ricontrollo** dopo le correzioni: se restano **`🔴 CRITICO`**, il rilascio resta **`BLOCCATO`** finché non vengono chiusi e rivalidati in un nuovo ciclo formale.
   - **Le 7 verifiche fisse:**
     1. **Integrità Dati, Migrazioni & Concorrenza:** backup automatico pre-migrazione/reset, script idempotenti, transazioni atomiche, nessun DB live/WAL in cartelle cloud, assenza di race condition su coda/file.
     2. **Sicurezza, Segreti & Limiti Input:** zero segreti in log/Git/Sync (uso DPAPI su Windows), validazione path/estensioni/dimensioni **prima** di allocare RAM (`MAX_PDF_MB`, `MAX_IMAGE_PIXELS`), zero SQL/XSS/command injection, bind su `127.0.0.1` + token mutazioni, zero porte/percorsi hardcoded.
     3. **Crittografia & Anti-Rollback (se presente):** algoritmi standard (`AES-256-GCM`, `Argon2id`, `HKDF`), `AAD` vincolante su ogni payload, verifica anti-downgrade/anti-rollback di manifest e versioni chiave.
     4. **Calcoli Deterministici & Casi Limite Dominio:** regole critiche applicate in codice (mai solo nel prompt AI), arrotondamenti/tolleranze testati sui bordi, nessun fallback silenzioso su stati ambigui (`DA_REVISIONARE` al posto di falsi `OK`).
     5. ***Poka-Yoke* & Accessibilità UI:** azioni distruttive protette da conferma chiara, spunte `[✓]` **disattivate di default** su eliminazioni, invii esterni, **salvataggio segreti/DPAPI** e privacy, ogni campo form con `id`/`name` + `<label for>`/`aria-label`, testi comprensibili in ufficio.
     6. **Script Operativi, Batch & Dipendenze:** `--dry-run` di default + `--write` esplicito su script di manutenzione/migrazione, test anti-regressione `.bat`/`.cmd`, `requirements.txt` esplicito + check `pip-audit`/VEX e licenze (zero GPL/AGPL).
     7. **Modularità & Copertura Test d'Errore:** rispetto della soglia righe sui nuovi file applicativi, presenza di test sui **percorsi di fallimento** (file corrotti, chiave errata, conflitto, timeout) e non solo sul caso felice.
2. **Livello 2 — Audit umano esterno (prima di Beta esterna e vendita):** revisione tecnica/sicurezza (Senior Developer/Security) + verifica contrattuale/privacy (Avvocato IT).
3. **Livello 3 — Collaudo sul campo:** test reali utente / aziende pilota con verbale tracciato.

---

## 5. Ordine Documentale ("4 Cassetti") & Controllo Silenzioso Scadenze

**Regola anti-dispersione:** *ciò che resta solo in una chat, alla chat successiva non esiste.* Ogni documento o decisione deve stare in **uno solo** di questi 4 cassetti, senza duplicati:

| Cassetto | Cosa contiene | Regola anti-confusione |
| :--- | :--- | :--- |
| **1. Cruscotto & Tempi** | `STATO_CORRENTE.md` (singolo progetto) + `CRUSCOTTO_GLOBALE.md` (scadenze trasversali) + `docs/registro_tempi_sviluppo.md` | Letti rapidamente all'avvio chat; **se tutto è in regola non si stampa nulla di lungo**. |
| **2. Coda Idee & Lavori** | `CODA_LAVORI.md` (lavori approvati per la versione) + `docs/idee_e_promemoria.md` (Prossime / Parcheggiate / Chiuse) | Niente muri di testo in una cella: se un'idea cresce, nella tabella resta titolo + link al file dedicato. |
| **3. Archivio Approfondimenti** | `docs/business/`, `docs/ricerche/` (1 file per `RIC-xx`), `docs/specifiche/`, `docs/collaudi/` | Ogni ricerca completata genera il proprio file e aggiorna stato + link in `coda_ricerche.md`. |
| **4. Regole & Telaio Comune** | `docs/governance/` (regole standard, checklist 7 controlli `COM-21`, flusso sessioni) | Identico per tutti i progetti. |

**Controllo silenzioso ("gestione per eccezioni"):** all'apertura di una nuova chat operativa (escluse domande scollegate) l'assistente controlla data odierna, stato e scadenze del progetto (più `CRUSCOTTO_GLOBALE.md` se presente):
- Se è tutto verde → al massimo 1 riga (*"Tutto in linea"*) e si passa subito al lavoro richiesto.
- Se c'è un allarme → segnalarlo in **2 righe essenziali** solo per: (a) **data superata o vicina**, (b) **bozza/discussione rimasta a metà**, (c) **blocco esterno in attesa**.
