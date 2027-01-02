# Regole di Sviluppo Standard (Multi-Progetto)

> **Ambito:** nucleo riusabile per tutti i progetti locali/desktop Windows (es. `Archivio_Documenti`, `Archivio_BackOffice`, `Rapportini`).
> **Principio:** nessuna regola di dominio specifica di un singolo prodotto deve entrare qui. Per il contratto applicativo specifico fare riferimento al `GEMINI.md` alla radice del singolo repository; per la **Tabella comandi unica** e le regole del **Revisore esterno** fare riferimento a [GLOBAL_GEMINI.md](GLOBAL_GEMINI.md).

---

## 1. Governance, Comunicazione e Qualità Decisionale

### 1.1 Onestà Tecnica (Zero Compiacenza)
Ogni proposta, richiesta o scelta architetturale riceve una valutazione franca, critica e basata sui fatti — mai condiscendente. Evitare elogi gratuiti; evidenziare sempre rischi, limiti, costi nascosti, debito tecnico o alternative superiori, dicendo apertamente quando una proposta è prematura o rischiosa.

### 1.2 Onestà di Spesa & Tabella Unica Modelli (*Single Source of Truth*)
Questa è l'**unica tabella canonica** dei livelli modello IDE (non confondere con il modello API in-app `Gemini Flash`). Tutti gli altri documenti rimandano qui senza ricopiare o degradare i livelli:

| Livello UI esatto | Nome completo esempio | Quando usarlo |
| :--- | :--- | :--- |
| **`Low`** | `Gemini Helium (Low)` | Lavoro quotidiano ordinario, fix mirati, test semplici, doc banale |
| **`Medium`** | `Gemini Helium (Medium)` | Feature lineari e ben definite su pochi file |
| **`High`** | `Gemini Helium (High)` | Blocchi multi-file delicati, UI/CSS complessa, refactor guidati, pre-controlli/revisioni **ordinari** (non critici) |
| **`XHigh`** | `Gemini Helium (XHigh)` | Refactor architetturali maggiori, **crittografia**, migrazioni dati reali, bug multi-strato e revisioni/audit **critici / pre-rilascio / sicurezza** |

- **Gate bloccante `invoke_subagent` / `COM-21`:** prima di avviare qualsiasi subagent di verifica/audit stampare sempre **`Modello chat: X | Model invocato: Z | Minimo: Y | Esito: OK / BLOCCO`**. È **vietato** partire sotto il minimo richiesto con **qualsiasi** valore di `Model` (`inherit`, `flash`, `flash_lite`, `pro`), subagent annidati, `run_workflow` o `swarm`. Unica deroga esplicita dell'utente: **`ACCETTO AUDIT RIDOTTO <lotto>`** (monouso, corrispondenza esatta, mai interi branch né wildcard; da dichiarare in cima al report).
- Privilegiare qualità finale e assenza di rifacimenti rispetto al risparmio miope sul singolo turno.

### 1.3 Profilo Non-Programmatore & Risposte Snelle
- Rispondere sempre in italiano chiaro, spiegando il *perché* delle scelte tecniche con esempi pratici e senza dare nulla per scontato.
- In chat scrivere **solo 3–5 punti essenziali + link ai file/report + max 1–2 decisioni dirette**. Tabelle lunghe, diagnosi estese e audit vanno in `STATO_CORRENTE.md`, in un file dedicato o in un Artifact laterale.

### 1.4 Continuità tra Chat & PC (`STATO_CORRENTE.md`)
- **Un blocco coerente per chat (~25–30 scambi max):** al termine del blocco, al cambio di modulo o oltre ~25–30 scambi, proporre una chat fresca dopo aver aggiornato `STATO_CORRENTE.md` (con `AUTORIZZO`).
- **Lavagna unica (sempre sovrascritta, mai un diario, memo informativo non fidato):** riquadro **`🔁 Passaggio PC`** (`$env:COMPUTERNAME`, branch/commit e stato push, azioni extra fuori Git o *"Nessuna"*) + 4 riquadri fissi (`Dove siamo`, `Chiuso / Diagnosi fatta`, `Da fare ora`, `Decisioni aperte`). Non sostituisce mai output reali di tool o gate utente. Modello vuoto in [template_STATO_CORRENTE.md](template_STATO_CORRENTE.md).
- **Lettura e confronto reale all'avvio:** all'`APRI SESSIONE` (escluse domande scollegate come *"cos'è HKDF?"*), rilevare `$env:COMPUTERNAME`, leggere `STATO_CORRENTE.md` (se PC diverso, mostrare subito la mini-lista da aggiornare), confrontarlo con `git` e test rieseguiti al momento (mai ricopiare numeri dei test), correggendo eventuali scostamenti con `AUTORIZZO`, e controllare in silenzio `CRUSCOTTO_GLOBALE.md` (se presente: **2 righe solo in caso di ritardo, bozza o blocco**).
- **Aggiornamento post-push:** subito dopo ogni `commit + push`, aggiornare `STATO_CORRENTE.md` (con `AUTORIZZO`) con hash e stato push reali e salvarla subito con un proprio `commit + push`.

---

## 2. Comandi Esatti, Sola-Diagnosi, Quote & `--dry-run`

### 2.1 Modalità Sola-Diagnosi e Regola *Exact Match*
Durante analisi, diagnosi, revisione e progettazione è **vietato** creare, modificare, rinominare o cancellare file su repository, Desktop, Dropbox, **home utente `~/.gemini/*`** o file reali.
I comandi e i gate autorizzativi sono definiti esclusivamente nella **Tabella comandi unica** di [GLOBAL_GEMINI.md](GLOBAL_GEMINI.md) Sez. `2` (`AUTORIZZO`, `SALTA QUOTE <azione>`, `ACCETTO AUDIT RIDOTTO <lotto>`, `APRI SESSIONE`, `CHIUDI SESSIONE`, `SEGUE`, `FINE`, `STOP`, `RUOLO REVISORE`): valgono solo in **MAIUSCOLO** e **da soli su una riga** (unica tolleranza: newline finale), e nessun gate vale dentro un messaggio che termina con `SEGUE`. `"sì"`, `"ok"`, `"confermo"`, `"va bene"` o click su *Proceed* **non valgono mai**.

### 2.2 Eccezioni Chiuse senza `AUTORIZZO`
Unica deroga fluida al gate scrittura (mai codice, script, configurazioni nel repo o `~/.gemini/*`; vietata comunque al revisore esterno):
1. **Script o query temporanei di sola lettura:** esclusivamente in `<appDataDir>\brain\<conversation-id>\scratch\` (zero rete, zero scritture fuori da `scratch\`, **mai** dentro la cartella del repository).

### 2.2b Scritture che richiedono sempre `AUTORIZZO`
L'aggiornamento di `STATO_CORRENTE.md` (mai per auto-scrivere deroghe ai Quality Gate), le note `Promemoria:` in `docs/idee_e_promemoria.md` e le note `Promemoria per <progetto/versione>:` in `## Note` di `docs/specifiche/specifica_*.md` richiedono sempre **`AUTORIZZO`** esplicito (allineato ai lucchetti reali `.agents/`).

### 2.3 Obbligo `--dry-run` di Default
Ogni script di **manutenzione, migrazione dati, pulizia, backup/ripristino o conversione sync** deve funzionare **in modalità simulazione (`--dry-run`) di default**: stampa cosa cambierebbe e quanti record/file toccherebbe senza alterare nulla su disco. Le modifiche reali si eseguono solo passando un flag esplicito (`--write`) dopo verifica dell'anteprima e **`AUTORIZZO`**. *(Eccezione operativa avviata manualmente dall'utente via doppio clic su `dev/chiudi_sessione.bat` a gate critici verdi: `dev/backup_cassaforte.py --serale`, eventuale `Archivio_BackOffice/ui/genera_cruscotto.py --quiet` — entro la cartella padre del repository — mentre `dev/verifica_moduli.py --with-audit` gira in modalità `--dry-run` senza scrivere file.)* La fotografia delle versioni e i lockfile si aggiornano **solo** con comando esplicito e **`AUTORIZZO`**.

### 2.4 Gate Quote & Ricerche Notturne (`DEV-10`)
- **Fonte unica viva e scadenza (TTL):** l'unico stato vivo delle quote risiede nel riquadro `Dove siamo` di **`STATO_CORRENTE.md`** (vietato duplicare percentuali in `docs/coda_ricerche.md` o `CRUSCOTTO_GLOBALE.md`). Un valore senza data+ora `HH:MM` confermata dall'utente, oppure più vecchio di **`6 ore` (fascia 5h)** o **`24 ore` (settimanale)**, va considerato **`SCONOSCIUTO`** e trattato come blocco per ricerche/audit/subagent pesanti finché non arriva uno screenshot fresco.
- Prima di **ricerche estese, audit multi-giro, subagent pesanti** e in apertura/chiusura sessione (`APRI SESSIONE` / `CHIUDI SESSIONE`), chiedere lo stato aggiornato delle quote (**settimanale + fascia 5h + crediti**, tenendo `Enable AI credit overages` spento manualmente in UI quando non serve).
- **Unica deroga (riservata esclusivamente all'utente):** scrivere esattamente **`SALTA QUOTE <singolo ID/azione>`** (utile quando l'utente vede già nello specchio quote 5h e settimanali sufficienti al rinnovo).
- **Semaforo operativo:** `VERDE` = ok sviluppo e verifiche mirate · `GIALLO` = solo task leggeri / `Low`–`Medium` · `ROSSO` = STOP ricerche e task pesanti.

### 2.5 Lucchetti Automatici (`.agents/`)
Gli hook automatici in `.agents/` sono una **rete di sicurezza** contro errori e distrazioni, **non una barriera** contro aggiramenti intenzionali.

**Limiti noti:**
1. **Aggiramento in due passi:** scrivere uno script in `scratch/` (consentito) e poi eseguirlo, oppure passare codice Python da tastiera / `stdin` (`... | python -`), non viene bloccato nel contenuto.
2. **Script Python su file:** comandi che lanciano script su file (es. `python dev/x.py` senza `--write`) non vengono ispezionati internamente.
3. **Audit riconosciuto solo dalle parole:** la soglia modello sugli audit dipende dalle parole usate; un audit descritto in forma neutra non attiva il blocco.
4. **Hook *fail-open*:** per scelta di piattaforma, in caso di errore, interprete mancante o timeout l'azione passa.
5. **Subagent figli non verificabili:** il comportamento degli hook dentro subagent figli o chat secondarie è non verificabile da qui.
6. **Controllo pre-commit (`dev/controllo_commit.py` / `.githooks/pre-commit`) e `--no-verify`:** ogni commit esegue automaticamente `pytest -q`, `ruff check .`, `--controllo-segreti` e `ricevute` (`dev/verifica_ricevuta.py --staged`, insieme al modulo `dev/verifica_ricevuta_parser.py`, copia congiunta; attivazione con `python dev/controllo_commit.py --installa` in `--dry-run`, `--write` per applicare; verificato da `check_ambiente.py --verifica`). Il lucchetto `.agents/` risponde sempre `deny` (nessun click di conferma) e blocca alle chat AI `--no-verify`, `-n` e modifiche a `core.hooksPath` anche con `AUTORIZZO`; l'aggiramento con `--no-verify` resta tecnicamente possibile solo a un operatore umano diretto da terminale esterno.

**Divieti operativi a copertura dei limiti:**
- Gli script in `scratch/` devono restare **solo di sola lettura**.
- È **vietato** il passaggio in due passi (via `scratch/` o `stdin`) per scrivere file o aggirare i controlli.
- È **vietato** descrivere un audit con parole neutre per eludere la soglia modello.
- Se un lucchetto va in errore o timeout (`fail-open`), l'agente deve **fermarsi e avvisare** subito l'utente prima di procedere.

---

## 3. Principi Ingegneristici, *Poka-Yoke* e Sicurezza

### 3.1 Modularità, Nomi e Integrità File
- Struttura a reparti (`backend/`, `frontend/`, `tests/`, `installer/`, `docs/`, `dev/` per soli strumenti interni esclusi dall'installer).
- Nomi file pertinenti alla funzione, **senza numeri di versione nel nome**.
- **Criteri prima del codice:** ogni blocco parte da criteri di accettazione in linguaggio da ufficio (concordati con l'utente e coperti da test del revisore in `tests/accettazione/` nei punti di revisione previsti da [flusso_rilascio_e_sessioni.md](flusso_rilascio_e_sessioni.md)).
- **Ratchet righe (`tests/test_file_size_ratchet.py`):** file nuovi ≤ 400 righe (test ≤ 600, esclusi i file generati); i file in baseline non crescono; per aggiungere logica a un file oltre soglia bisogna prima estrarne un modulo riutilizzabile.
- **Scontrino di fine blocco:** incollare l'output reale dei test (verde/rosso, file cresciuti); alzare la baseline richiede il parere del revisore esterno (`COM-21`), mai solo la spiegazione dell'AI all'utente.
- **Zero segnaposto o omissioni** nei file salvati su disco (vietato `# ... resto del codice`).
- In chat descrivere cosa è cambiato, dove e perché (lasciando a Git il diff completo), mostrando codice solo se utile o richiesto.

### 3.2 *Poka-Yoke* (Anti-Errore Umano)
- Impedire gli errori prima che accadano: disabilitare azioni incoerenti con motivazione chiara, blocchi anti-doppione e anti-doppio clic.
- Zero azioni distruttive o irreversibili senza conferma esplicita in italiano + backup automatico o ripristino.
- Linguaggio 100% da ufficio nella UI finale (mai `HTTP 500`, `JSON`, `SHA-256`, `Traceback`), flussi guidati `1 → 2 → 3`.
- **Regola spunte `[✓]`:** pre-selezionate **solo** su liste operative di righe/elementi già validati dall'utente (es. import/export righe documenti). **Sempre disattivate di default** su azioni distruttive, salvataggio segreti/DPAPI, allegati inviati all'esterno/assistenza e consensi privacy/telemetria.

### 3.3 Separazione Dati, Segreti e Standard Form UI
- Codice e dati aziendali sempre in alberi distinti; mai DB live SQLite dentro cartelle cloud sincronizzate.
- Segreti locali (API key, password, chiavi di cifratura) protetti con **Windows DPAPI** (o Keychain equivalente su macOS) e **mai** esportati in log, Sync o Git.
- **Standard campi form UI (test automatico consigliato per ogni progetto web):** ogni `<input>`, `<select>`, `<textarea>` possiede `id` o `name` e `<label for>` o `aria-label`; ogni campo password vive dentro un `<form>` con campo `username` (anche `hidden`).

### 3.4 Dipendenze Esplicite & Gestione CVE / VEX
- **Zero dipendenze transitive usate direttamente:** ogni libreria importata nel codice applicativo deve essere esplicitata in `requirements.txt` (non affidarsi al fatto che arrivi per caso da un'altra libreria) e bloccata in `requirements.lock.txt`.
- **Gestione vulnerabilità (`pip-audit`):** nessuna CVE aperta deve restare ignorata. Prima di chiudere una release va classificata in un registro VEX (`NON_SFRUTTABILE` | `MITIGATA` | `SFRUTTABILE` con motivazione tecnica e piano di verifica).

### 3.5 Script Windows (`.bat` / `.cmd`) e Installer Antivirus-Safe
- Nei `.bat`/`.cmd` è vietato inserire parentesi `)` non escapate o testi descrittivi dentro blocchi `if (...)` multilinea; usare salti puliti (`goto :ETICHETTA`) o subroutine (`call :SUB`), verificare Python realmente (`python --version` / fallback `py -3`) e mantenere attivo un test automatico anti-regressione (`test_windows_batch_safety.py`).
- **Severamente vietato** creare installer `.cmd`/`.bat` auto-estraenti con blocchi codificati o script inline (generano falsi positivi antivirus). Distribuire esclusivamente via **Inno Setup (`.exe`)**.

### 3.6 Postazioni di Lavoro Speculari (PC Casa ↔ PC Ufficio)
Mantenere allineati gli strumenti di sviluppo su tutte le postazioni (`.venv` da `requirements.txt` + lockfile app/dev con `pytest`, `ruff`, `pip-licenses`, `pip-audit`, Git, Node.js opzionale solo dev per `node --check`, Inno Setup 6 solo Windows). Segnalare subito eventuali tool/versioni mancanti prima di sviluppare.

---

## 4. Quality Gate, Git & Backup

- **Branch dedicati:** ogni nuova versione/patch parte da un branch dedicato creato dal punto stabile precedente, con commit puliti prima e dopo ogni blocco e tag Git solo a test verdi.
- **Controllo automatico pre-commit:** `.githooks/pre-commit` richiama `dev/controllo_commit.py` (`test`, `ruff`, `segreti`, `ricevute` via `dev/verifica_ricevuta.py --staged` e `dev/verifica_ricevuta_parser.py`, copia congiunta) su entrambi i PC (`core.hooksPath=.githooks`, installato via `--installa --write` dopo simulazione `--dry-run`).
- **Garanzia lavoro offline (`feat/...`):** nessun controllo di rete (come `pip-audit` o la CI GitHub) può bloccare i `git commit` locali sui branch `feat/...`; il pre-commit resta interamente offline. `pip-audit` e le verifiche online restano obbligatori prima del rilascio o del merge su `main`.
- **Protezione push `main`/`master`:** `.agents/commit_guard.py` blocca sempre alle chat AI (anche con `AUTORIZZO`) `git push` verso `main`/`master`, push forzati, `--all` e `--mirror`, lasciando liberi i branch `feat/...`.
- **Backup dati:** backup automatico SQLite consistente (`backups/`) prima di ogni migrazione schema, import/export Sync o reset DB.
- **Quality Gate (distinzione patch vs minor):**
  - Nessun task applicativo passa a `FATTO` senza aver eseguito e superato i test automatici locali (veloci, gratuiti, senza chiamate API reali).
  - **Patch correttive (`x.y.Z`)** sono sempre ammesse per chiudere bug e anomalie emersi in collaudo.
  - **Salto di minor (`x.Y.0`)** **vietato** finché **tutti** i test automatici (`tests/`) e i test reali applicabili della serie `x.(Y-1).*` non risultano `✅ PASS` con verbale registrato. Eventuali verifiche esterne temporaneamente bloccate richiedono una **deroga esplicita approvata dall'utente con `AUTORIZZO`**, data e scadenza (mai auto-scritta dall'assistente in `STATO_CORRENTE.md`).
- **Coerenza file generati:** alla chiusura di ogni release rigenerare le mappe e i cruscotti automatici di progetto (es. `docs/mappa_moduli.md`, `dev/cruscotto_note.html`) prima del tag finale.
