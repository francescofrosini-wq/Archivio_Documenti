# Regole di Sviluppo Standard (Multi-Progetto)

> **Ambito:** nucleo riusabile per tutti i progetti locali/desktop Windows (es. `Archivio_Documenti`, `Archivio_BackOffice`, `Rapportini`).
> **Principio:** nessuna regola di dominio specifica di un singolo prodotto deve entrare qui. Per il contratto applicativo specifico fare riferimento al `GEMINI.md` alla radice del singolo repository.

---

## 1. Governance, Comunicazione e Qualità Decisionale

### 1.1 Onestà Tecnica (Zero Compiacenza)
Ogni proposta, richiesta o scelta architetturale riceve una valutazione franca, critica e basata sui fatti — mai condiscendente. Evitare elogi gratuiti; evidenziare sempre rischi, limiti, costi nascosti, debito tecnico o alternative superiori, dicendo apertamente quando una proposta è prematura o rischiosa.

### 1.2 Onestà di Spesa (Scelta Consapevole del Modello)
Prima di avviare ogni nuovo blocco di sviluppo segnalare sempre il **nome intero del modello/livello** più adatto (es. **`Gemini Helium (Low)`**, **`Gemini Helium (Medium)`**, **`Gemini Helium (High)`**, **`Gemini Helium (XHigh)`** — mai solo la fascia generica):
- **Low:** fix mirati, test semplici, documentazione banale.
- **Medium:** feature lineari e ben definite su pochi file.
- **High:** blocchi multi-file delicati, UI/CSS complessa, refactor guidati, revisioni finali.
- **Extra High:** refactor architetturali maggiori, crittografia, bug ostici multi-strato, audit di sicurezza *Avvocato del Diavolo*.

Privilegiare qualità finale e assenza di rifacimenti rispetto al risparmio miope sul singolo turno.

### 1.3 Profilo Non-Programmatore & Risposte Snelle
- Rispondere sempre in italiano chiaro, spiegando il *perché* delle scelte tecniche con esempi pratici e senza dare nulla per scontato.
- In chat scrivere **solo 3–5 punti essenziali + link ai file/report + max 1–2 decisioni dirette**. Tabelle lunghe, diagnosi estese e audit vanno in `STATO_CORRENTE.md`, in un file dedicato o in un Artifact laterale.

### 1.4 Continuità tra Chat & PC (`STATO_CORRENTE.md`)
- **Un blocco coerente per chat (~25–30 scambi max):** al termine del blocco, al cambio di modulo o oltre ~25–30 scambi, proporre una chat fresca dopo aver aggiornato `STATO_CORRENTE.md`.
- **Lavagna unica (sempre sovrascritta, mai un diario):** 4 riquadri fissi (`Dove siamo`, `Chiuso / Diagnosi fatta`, `Da fare ora`, `Decisioni aperte`). Modello vuoto in [template_STATO_CORRENTE.md](template_STATO_CORRENTE.md).
- **Lettura automatica:** al primo messaggio di una nuova chat sul progetto (salvo domande scollegate), leggere **sempre** `STATO_CORRENTE.md` prima di proporre azioni e mostrare un riepilogo di 5–8 righe.

---

## 2. Gate `AUTORIZZO` Tassativo, Monouso & `--dry-run`

### 2.1 Modalità Sola-Diagnosi e `AUTORIZZO` Monouso
- Durante analisi, diagnosi, audit e progettazione è **vietato** creare, modificare, rinominare o cancellare file applicativi, script, configurazioni o documenti tecnici.
- Nessuna scrittura su disco avviene senza un messaggio esplicito dell'utente contenente **`AUTORIZZO`** seguito dall'elenco puntuale di `filepath` o `ID` di coda approvati.
- **Carattere monouso:** ogni `AUTORIZZO` vale **esclusivamente per il singolo blocco approvato** e **scade immediatamente** appena concluso l'intervento elencato. Non si eredita a turni successivi, non copre file extra emersi in corso d'opera e non si desume da approvazioni generiche ("ok", "vai", click su *Proceed* di un report senza lista file). Qualsiasi variazione di perimetro richiede un nuovo `AUTORIZZO`.

### 2.2 Eccezioni Chiuse per Sole Note
Uniche deroghe fluide al gate (limitate **solo** a questi percorsi, mai codice/script/configurazioni):
1. **`STATO_CORRENTE.md`:** aggiornabile a fine blocco, diagnosi, `pausa` o `chiudi sessione`.
2. **`docs/idee_e_promemoria.md`:** aggiornabile quando il messaggio utente inizia con `Promemoria:` per un'idea generale / modulo futuro.
3. **Sezione `## Note` di `docs/specifica_*.md`:** aggiornabile quando il messaggio utente inizia con `Promemoria per <progetto/versione>:`.

### 2.3 Obbligo `--dry-run` di Default
Ogni script di **manutenzione, migrazione dati, pulizia, backup/ripristino o conversione sync** deve funzionare **in modalità simulazione (`--dry-run`) di default**: stampa cosa cambierebbe e quanti record/file toccherebbe senza alterare nulla su disco. Le modifiche reali si eseguono solo passando un flag esplicito (es. `--apply` o `--esegui`) dopo verifica dell'anteprima.

*(Nota di tracciabilità: i dettagli letterali eventualmente presenti in `Rapportini/GEMINI.md` non sono leggibili fuori workspace; questa sezione codifica il principio operativo concordato. Allineare il testo esatto quando i due repository verranno fusi in un unico kit condiviso.)*

---

## 3. Principi Ingegneristici, *Poka-Yoke* e Sicurezza

### 3.1 Modularità, Nomi e Integrità File
- Struttura a reparti (`backend/`, `frontend/`, `tests/`, `installer/`, `docs/`, `dev/` per soli strumenti interni esclusi dall'installer).
- Nomi file pertinenti alla funzione, **senza numeri di versione nel nome**, dimensioni mirate sotto ~350–400 righe.
- **Zero segnaposto o omissioni** nei file salvati su disco (vietato `# ... resto del codice`).
- In chat descrivere cosa è cambiato, dove e perché (lasciando a Git il diff completo), mostrando codice solo se utile o richiesto.

### 3.2 *Poka-Yoke* (Anti-Errore Umano)
- Impedire gli errori prima che accadano: disabilitare azioni incoerenti con motivazione chiara, blocchi anti-doppione e anti-doppio clic.
- Zero azioni distruttive o irreversibili senza conferma esplicita in italiano + backup automatico o ripristino.
- Linguaggio 100% da ufficio nella UI finale (mai `HTTP 500`, `JSON`, `SHA-256`, `Traceback`), flussi guidati `1 → 2 → 3`.
- **Regola spunte `[✓]`:** pre-selezionate **solo** su liste operative di righe/elementi già validati dall'utente (es. import/export righe documenti). **Sempre disattivate di default** su azioni distruttive, allegati inviati all'esterno/assistenza e consensi privacy/telemetria.

### 3.3 Separazione Dati, Segreti e Standard Form UI
- Codice e dati aziendali sempre in alberi distinti; mai DB live SQLite dentro cartelle cloud sincronizzate.
- Segreti locali (API key, password, chiavi di cifratura) protetti con **Windows DPAPI** (o Keychain equivalente su macOS) e **mai** esportati in log, Sync o Git.
- **Standard campi form UI (test automatico consigliato per ogni progetto web):** ogni `<input>`, `<select>`, `<textarea>` possiede `id` o `name` e `<label for>` o `aria-label`; ogni campo password vive dentro un `<form>` con campo `username` (anche `hidden`).

### 3.4 Dipendenze Esplicite & Gestione CVE / VEX
- **Zero dipendenze transitive usate direttamente:** ogni libreria importata nel codice applicativo deve essere dichiarata esplicitamente in `requirements.txt` (non affidarsi al fatto che arrivi per caso da un'altra libreria) e bloccata in `requirements.lock.txt`.
- **Gestione vulnerabilità (`pip-audit`):** nessuna CVE aperta deve restare ignorata. Prima di chiudere una release va classificata in un registro VEX (`NON_SFRUTTABILE` | `MITIGATA` | `SFRUTTABILE` con motivazione tecnica e piano di verifica).

### 3.5 Script Windows (`.bat` / `.cmd`) e Installer Antivirus-Safe
- Nei `.bat`/`.cmd` è vietato inserire parentesi `)` non escapate o testi descrittivi dentro blocchi `if (...)` multilinea; usare salti puliti (`goto :ETICHETTA`) o subroutine (`call :SUB`), verificare Python realmente (`python --version` / fallback `py -3`) e mantenere attivo un test automatico anti-regressione (`test_windows_batch_safety.py`).
- **Severamente vietato** creare installer `.cmd`/`.bat` auto-estraenti con blocchi codificati o script inline (generano falsi positivi antivirus). Distribuire esclusivamente via **Inno Setup (`.exe`)**.

### 3.6 Postazioni di Lavoro Speculari (PC Casa ↔ PC Ufficio)
Mantenere allineati gli strumenti di sviluppo su tutte le postazioni (`.venv` da `requirements.txt` + lockfile, `pytest`, `ruff`, `pip-audit`, Git, Inno Setup 6). Segnalare subito eventuali tool/versioni mancanti prima di sviluppare.

---

## 4. Quality Gate, Git & Backup

- **Branch dedicati:** ogni nuova versione/patch parte da un branch dedicato creato dal punto stabile precedente, con commit puliti prima e dopo ogni blocco e tag Git solo a test verdi.
- **Backup dati:** backup automatico SQLite consistente (`backups/`) prima di ogni migrazione schema, import/export Sync o reset DB.
- **Quality Gate (distinzione patch vs minor):**
  - Nessun task applicativo passa a `FATTO` senza aver eseguito e superato i test automatici locali (veloci, gratuiti, senza chiamate API reali).
  - **Patch correttive (`x.y.Z`)** sono sempre ammesse per chiudere bug e anomalie emersi in collaudo.
  - **Salto di minor (`x.Y.0`)** **vietato** finché **tutti** i test automatici (`tests/`) e i test reali applicabili della serie `x.(Y-1).*` non risultano `✅ PASS` con verbale registrato. Eventuali verifiche esterne temporaneamente bloccate richiedono una **deroga esplicita scritta dall'utente** in `STATO_CORRENTE.md` con scadenza.
- **Coerenza file generati:** alla chiusura di ogni release rigenerare le mappe e i cruscotti automatici di progetto (es. `mappa_moduli.md`, `cruscotto_note.html`) prima del tag finale.
