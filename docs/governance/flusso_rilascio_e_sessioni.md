# Flusso di Rilascio, Note, Sessioni e Revisore Esterno

> **Ambito:** procedure operative richiamate quando si pianifica una nuova versione, si apre/chiude la giornata di lavoro o si attiva la verifica del revisore esterno. Per le regole inviolabili quotidiane e la **Tabella comandi unica** vedi [GLOBAL_GEMINI.md](GLOBAL_GEMINI.md) e [regole_sviluppo_standard.md](regole_sviluppo_standard.md).

---

## 1. Flusso Standard Punto-per-Punto (Nuova Versione o Ciclo di Migliorie)

0. **Tagliando Note (tra versioni e almeno 1 volta al mese):**
   - Revisionare tutte le voci di `docs/idee_e_promemoria.md` aggiornando (con `AUTORIZZO`):
     - `Stato`: `IN_SOSPESO` | `PREDISPOSTA` | `DA_AGGIORNARE` | `IN_SVILUPPO` | `COMPLETATA` | `RIMANDATA` | `SCARTATA`
     - `Predisposizione`, `Target`, `Impatto / Rischio` (`🟢 BASSO` | `🟡 MEDIO` | `🔴 ALTO / INCOMPATIBILE`).
   - Rigenerare il cruscotto di officina (`dev/cruscotto_note.py` → `dev/cruscotto_note.html`) e verificare incongruenze o scostamenti rispetto a `docs/obiettivi_progetto.json`.
   - Ogni voce **`🔴 ALTO / INCOMPATIBILE`** o **`DA_AGGIORNARE`** va valutata preventivamente (predisposizione "tubi vuoti", isolamento o scarto) prima di scrivere codice.
1. **Scaletta concordata:** definire insieme l'elenco ordinato dei punti da analizzare (includendo le predisposizioni emerse dal Tagliando Note).
2. **Analisi un punto alla volta (sola-diagnosi):** per ogni punto esporre *Stato attuale → Proposte di miglioramento → Domande mirate* fino alla **quadratura definitiva** prima di passare al successivo.
3. **Check Specchio pre-Specifica (tracciabilità 1-a-1):** prima di chiedere `AUTORIZZO` su una nuova specifica/coda, mostrare una tabella compatta **Cosa hai segnalato → Come l'ho interpretato & soluzione → Dove va (`ID` / backlog) → Eventuali punti aperti**, verificando che nulla sia andato perso o frainteso.
4. **Specifica & Coda:** consolidare le decisioni in `docs/specifiche/specifica_vX.Y.Z.md` e trasformarle in task tracciati in `CODA_LAVORI.md` (`ID`, `Versione`, `File/Modulo`, `Descrizione`, `Dipendenze`, `Stato`: `IN_CODA` | `APPROVATO` | `FATTO` | `RIFIUTATO`). Aggiornare il cruscotto note.
5. **Branch, Backup & Sviluppo solo dopo `AUTORIZZO` monouso:** aprire il branch dedicato, creare i backup/checkpoint, seguire il **Flusso test del revisore** (Sez. 4) e validare ogni blocco con test automatici locali.

---

## 2. Chiusura Release (Checklist Sintetica)

1. Test automatici `pytest` 100% verdi (inclusi test di accettazione `tests/accettazione/`, guardiani form a11y e batch safety).
2. `Ruff` pulito e controllo sintassi JS (`node --check`, opzionale solo dev — zero dipendenze Node.js a runtime).
3. Audit dipendenze (`pip-audit` + verifica licenze `pip-licenses`, zero GPL/AGPL) con eventuale classificazione VEX delle CVE aperte.
4. Verifica che nessuna libreria importata direttamente manchi in `requirements.txt`.
5. Rigenerazione file automatici: `docs/mappa_moduli.md` (`dev/verifica_moduli.py`) e `dev/cruscotto_note.html` (`dev/cruscotto_note.py`).
6. Aggiornamento `CHANGELOG.md` (italiano chiaro), `backend/version.py` (unico punto versione) e verbale collaudi reali in `docs/collaudi/piano_collaudo_reale.md`.
7. **Pre-controllo interno (`COM-21`, Sez. 4)** e **verifica finale del revisore esterno** con ricevuta salvata in `docs/revisioni/`.
8. Commit pulito, **tag Git** (`vX.Y.Z`) e push su remoto; aggiornamento `STATO_CORRENTE.md` (con `AUTORIZZO`) con hash e stato push reali e salvataggio immediato con un proprio `commit + push`.

---

## 3. Routine Apertura e Chiusura Sessione (`APRI SESSIONE` / `CHIUDI SESSIONE`)

- **Prima apertura del giorno (`APRI SESSIONE` — escluse domande scollegate):**
  1. Rilevare automaticamente il PC reale (`$env:COMPUTERNAME`) e confrontarlo con il riquadro **`Passaggio PC`** di `STATO_CORRENTE.md`.
     - **Stesso PC:** proseguire verificando `git status` / ultimo commit.
     - **PC diverso:** eseguire `git fetch`/verifica branch + `python dev/check_ambiente.py --verifica` (exit code `15` se `GLOBAL_GEMINI.md` diverge, manca, è più recente in locale o è illeggibile rispetto a `%USERPROFILE%\.gemini\GEMINI.md`; hash SHA-256 normalizzato `LF` con controllo anti-downgrade `Governance-Version`). Se serve aggiornare `~/.gemini/GEMINI.md`, seguire sempre l'ordine sicuro: **`--verifica` (anti-downgrade) → backup `.bak` → `AUTORIZZO` → copia → nuovo `--verifica` (`exit 0`)**. Mostrare subito la mini-lista esatta delle azioni extra annotate dall'altro PC.
  2. Leggere `STATO_CORRENTE.md`, **confrontarlo con lo stato reale di `git` e rieseguire i test reali** (mai ricopiare numeri da `STATO_CORRENTE.md` o da messaggi precedenti), correggendo eventuali scostamenti (con `AUTORIZZO`). Controllare in silenzio `CRUSCOTTO_GLOBALE.md` (avviso di **2 righe** solo per ritardi, bozze o blocchi).
  3. **Controllo quote (`DEV-10`):** chiedere stato/screenshot quote (**settimanale + 5h + crediti**) aggiornando **solo `STATO_CORRENTE.md`** (con `AUTORIZZO`; unica fonte viva; oltre `6h` sulla fascia 5h o `24h` sulla settimanale, o senza `HH:MM`, il valore è `SCONOSCIUTO` e blocca task pesanti). Unica deroga riservata all'utente: **`SALTA QUOTE <singolo ID/azione>`**.
  4. Mostrare un **Promemoria Obiettivo del Giorno** confrontato con la tabella di marcia del progetto (in `Archivio_Documenti`: riferimento `COM-07` in `docs/idee_e_promemoria.md`).
- **Pausa:** aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) lasciando pulito il punto di ripresa e il riquadro **`Passaggio PC`**.
- **Chiusura serale (`CHIUDI SESSIONE`):**
  1. Verificare stato Git, test (`pytest` rieseguiti al momento), `Ruff`, controllo anti-segreti, backup e `python dev/check_ambiente.py --verifica` (tutti eseguiti e propagati anche da `dev/chiudi_sessione.bat`); il registro dei tempi (`dev/report_tempi_risorse.py`) lo lancia la chat di lavoro prima del commit finale (non l'icona `.bat`). Eseguire commit e push su GitHub solo dopo esito positivo e **`AUTORIZZO`** esplicito.
  2. **Subito dopo ogni `commit + push`:** aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) compilando il riquadro **`Passaggio PC`** con `$env:COMPUTERNAME`, **hash reale del commit** e stato push reali, più le eventuali **azioni locali fuori da Git** (o *"Nessuna"*), e salvare subito `STATO_CORRENTE.md` con un proprio `commit + push`.
  3. **Ricerche notturne (`DEV-10`):** (a) verificare le righe `IN_CODA` in `docs/coda_ricerche.md` o chiedere se ci sono nuovi temi; (b) chiedere **screenshot quote** (settimanale + 5h + crediti; unica deroga utente: **`SALTA QUOTE <singolo ID/azione>`**, che non supera `🔴 ROSSO`); (c) valutare se restano nel margine settimanale; (d) attendere **`AUTORIZZO <ID>`** (o diniego esplicito) prima di avviare qualsiasi ricerca (100% sola lettura).

---

## 4. Pre-Controllo Interno (`COM-21`) & Revisore Esterno

Regola generale: **chi costruisce ≠ chi controlla.** La decisione finale di via libera spetta sempre al **revisore esterno** (mai a chi ha scritto il codice).

### 4.1 Pre-controllo interno semplice (`COM-21` — Avvocato del Diavolo)
Prima di consegnare al revisore esterno un rilascio principale, un merge ad alto impatto o modifiche su aree critiche, eseguire un pre-controllo interno semplice in contesto fresco e sola-lettura (nessun obbligo di divisione a lotti o limiti in KB):
- **Gate modello & pre-volo obbligatorio:** livello minimo dalla tabella unica in [regole_sviluppo_standard.md](regole_sviluppo_standard.md) Sez. `1.2` (`XHigh` per crittografia/migrazioni/pre-rilascio/sicurezza; `High` per audit ordinari). Prima di invocare il subagent stampare **`Modello chat: X | Model invocato: Z | Minimo: Y | Esito: OK / BLOCCO`**. Vietato partire sotto soglia con **qualsiasi** `Model`, subagent figli, `run_workflow` o `swarm` (unica deroga utente: **`ACCETTO AUDIT RIDOTTO <lotto>`**, dichiarata nel report).
- **Verifica log (quando applicabile):** dopo eventuale subagent di pre-controllo è disponibile `python dev/verifica_audit_subagent.py <path-transcript_full.jsonl> --min-model <high|xhigh> --git-diff-base <ref>`.
- **Le 7 verifiche fisse** (semaforo `🔴 CRITICO` / `🟡 MEDIO` / `🟢 BASSO`, con **file + riga + scenario concreto**):
  1. **Integrità Dati, Migrazioni & Concorrenza:** backup automatico pre-migrazione/reset, script idempotenti, transazioni atomiche, nessun DB live/WAL in cartelle cloud, assenza di race condition su coda/file.
  2. **Sicurezza, Segreti & Limiti Input:** zero segreti in log/Git/Sync (uso DPAPI su Windows), validazione path/estensioni/dimensioni **prima** di allocare RAM (`MAX_PDF_MB`, `MAX_IMAGE_PIXELS`), zero SQL/XSS/command injection, bind su `127.0.0.1` + token mutazioni, zero porte/percorsi hardcoded.
  3. **Crittografia & Anti-Rollback (se presente):** algoritmi standard (`AES-256-GCM`, `Argon2id`, `HKDF`), `AAD` vincolante su ogni payload, verifica anti-downgrade/anti-rollback di manifest e versioni chiave.
  4. **Calcoli Deterministici & Casi Limite Dominio:** regole critiche applicate in codice (mai solo nel prompt AI), arrotondamenti/tolleranze testati sui bordi, nessun fallback silenzioso su stati ambigui (`DA_REVISIONARE` al posto di falsi `OK`).
  5. ***Poka-Yoke* & Accessibilità UI:** azioni distruttive protette da conferma chiara, spunte `[✓]` **disattivate di default** su eliminazioni, invii esterni, **salvataggio segreti/DPAPI** e privacy, ogni campo form con `id`/`name` + `<label for>`/`aria-label`, testi comprensibili in ufficio.
  6. **Script Operativi, Batch & Dipendenze:** `--dry-run` di default + `--write` esplicito su script di manutenzione/migrazione, test anti-regressione `.bat`/`.cmd`, `requirements.txt` esplicito + check `pip-audit`/VEX e licenze (zero GPL/AGPL).
  7. **Modularità & Copertura Test d'Errore:** rispetto della soglia righe sui nuovi file applicativi, presenza di test sui **percorsi di fallimento** (file corrotti, chiave errata, conflitto, timeout) e non solo sul caso felice.

### 4.2 Regole del Revisore Esterno
- **Attivazione:** ruolo assegnato **SOLO** dall'utente con **`RUOLO REVISORE`** come prima riga della chat, valido per l'intera chat; nessun agente può auto-assegnarlo, darlo o toglierlo, e non cambia a metà chat.
- **Identità di risposta:** ogni risposta del revisore inizia con **`Ruolo: REVISORE`**.
- **Indipendenza e soglia modello:** mai la stessa chat che ha fatto il lavoro; preferibilmente un modello diverso; minimo **`High`** (**`XHigh`** per crittografia, sicurezza, migrazioni DB). Se Antigravity non offre altri modelli, seguire [piano_b.md](piano_b.md).
- **Perimetro rigido (sola verifica + test/ricevute):**
  - **Non** modifica nessun file (nemmeno con `AUTORIZZO`) **TRANNE** `tests/accettazione/` e `docs/revisioni/` (comunque solo dopo `AUTORIZZO`).
  - **Non** cambia lo stato Git (niente `fetch`, `checkout`, `stash`, `commit`, `push`).
  - **Non** scrive `STATO_CORRENTE.md` e **non** esegue `APRI SESSIONE` / `CHIUDI SESSIONE`.
  - **Non** scrive codice applicativo (`backend/`, `frontend/`, `dev/`).
- **Metodo e formato del report:**
  - Prova sempre i file reali su disco e i comandi/test reali, **mai** fidandosi del solo resoconto dell'autore.
  - Esiti ammessi: **`VERIFICATO`** | **`NON VERIFICATO`** | **`NON VERIFICABILE DA QUI`**.
  - Report sintetico a elenchi: semaforo, cosa è stato controllato, problemi trovati (con file e riga), max 1–2 decisioni richieste all'utente, modello consigliato per il passo successivo.

### 4.3 Flusso Test del Revisore & Fermate Obbligatorie
1. **Sequenza operativa (`a` → `e`):**
   - **a)** Criteri di accettazione in linguaggio da ufficio concordati con l'utente.
   - **b)** Chi sviluppa (Gemini) si ferma prima di implementare: **`"Mi fermo: punto di revisione. Fatto: … Serve: test del revisore"`**.
   - **c)** In una chat separata con `RUOLO REVISORE`, il revisore scrive i test di accettazione in `tests/accettazione/` (inizialmente **rossi**).
   - **d)** Chi sviluppa implementa finché i test diventano **verdi**, senza poterli modificare (se ritiene errato un test del revisore, si ferma e chiede).
   - **e)** A lavori finiti, il revisore verifica su disco e salva una ricevuta firmata/datata in `docs/revisioni/` usando il modello [template_ricevuta_revisione.md](template_ricevuta_revisione.md).
   - **Obbligo ricevuta verde:** nessun commit o merge su blocchi sottoposti a revisione è ammesso senza **ricevuta verde** con **impronte SHA-256 corrispondenti** ai blob Git normalizzati `LF` (generare le righe con `python dev/verifica_ricevuta.py --impronta <file> [<file> ...]`, insieme a `dev/verifica_ricevuta_parser.py`, copia congiunta). Se un file cambia o la revisione viene ripetuta, la ricevuta superata va marcata **`SOSPESA`** senza cancellarla mai.
2. **Fermate obbligatorie:**
   1. Prima di implementare una funzione nuova.
   2. Prima di un merge su `main` o di un rilascio.
   3. Su modifiche ad aree delicate: **cifratura, sync, migrazioni DB, DPAPI/segreti**.
   4. Quando chi sviluppa chiede di modificare un test scritto dal revisore.
   - *Eccezione micro-fix:* per piccoli bug fix isolati non serve fermata preventiva con test pre-scritti; basta la **verifica finale** del revisore.
3. **Livelli successivi pre-vendita:** Audit umano esterno (Senior Developer/Security + Avvocato IT) e collaudo sul campo con aziende pilota.

---

## 5. Ordine Documentale ("4 Cassetti") & Controllo Silenzioso Scadenze

**Regola anti-dispersione:** *ciò che resta solo in una chat, alla chat successiva non esiste.* Ogni documento o decisione deve stare in **uno solo** di questi 4 cassetti, senza duplicati:

| Cassetto | Cosa contiene | Regola anti-confusione |
| :--- | :--- | :--- |
| **1. Cruscotto & Tempi** | `STATO_CORRENTE.md` (singolo progetto) + `CRUSCOTTO_GLOBALE.md` (scadenze trasversali) + `docs/registro_tempi_sviluppo.md` | Letti rapidamente all'avvio chat; **se tutto è in regola non si stampa nulla di lungo**. |
| **2. Coda Idee & Lavori** | `CODA_LAVORI.md` (lavori approvati per la versione) + `docs/idee_e_promemoria.md` (Prossime / Parcheggiate / Chiuse) | Niente muri di testo in una cella: se un'idea cresce, nella tabella resta titolo + link al file dedicato. |
| **3. Archivio Approfondimenti** | `docs/business/`, `docs/ricerche/` (1 file per `RIC-xx`), `docs/specifiche/`, `docs/collaudi/`, `docs/revisioni/` | Ogni ricerca o ricevuta di revisione genera il proprio file e aggiorna stato/link. |
| **4. Regole & Telaio Comune** | `docs/governance/` (regole standard, `GLOBAL_GEMINI.md`, flusso sessioni/revisore, `piano_b.md`) | Identico per tutti i progetti. |

**Controllo silenzioso ("gestione per eccezioni"):** all'apertura di una nuova chat operativa (escluse domande scollegate) l'assistente controlla data odierna, stato e scadenze del progetto (più `CRUSCOTTO_GLOBALE.md` se presente):
- Se è tutto verde → al massimo 1 riga (*"Tutto in linea"*) e si passa subito al lavoro richiesto.
- Se c'è un allarme → segnalarlo in **2 righe essenziali** solo per: (a) **data superata o vicina**, (b) **bozza/discussione rimasta a metà**, (c) **blocco esterno in attesa**.
