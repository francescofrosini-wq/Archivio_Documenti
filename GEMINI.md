# Contratto, Architettura e Regole Operative — Archivio Documenti Pro (Nuova Serie v0.x → v1.0)

## 1. Obiettivo, Ambiente e Distribuzione
Archivio Documenti Pro è un'applicazione locale (`127.0.0.1:8765`) basata su FastAPI, SQLite (WAL) e interfaccia web modulare (HTML/CSS/JS nativo, zero dipendenze Node.js) progettata per funzionare su **2 PC non collegati alla stessa rete**, mantenuti allineati tramite una **cartella Sync condivisa** (es. Dropbox, OneDrive o Google Drive).

- **Installazione e aggiornamento:** il software viene distribuito tramite **un unico file di installazione Windows** (che installa o aggiorna l'applicazione senza mai toccare i dati aziendali locali o la cartella Sync).
- **Perimetro funzionale del programma finito:**
  - Ingresso multi-canale: upload multiplo PDF/scansioni, FatturaPA XML/P7M, cartella osservata (*watch folder*), Email/PEC.
  - Archiviazione, verifica contabile e riconciliazione (DDT, Fatture, Note di Credito, Bolle di Reso, Conti Visione, Offerte, Preventivi, Listini).
  - Anagrafica articoli, storico prezzi fornitori, tracciabilità bobine, gestione cantieri/commesse, esportazioni avanzate (Excel, CSV, PDF riepilogativi).

## 2. Regole di Dominio, Estrazione e Calcolo (INVIOLABILI)
Ogni regola seguente deve essere applicata **in codice deterministico** e coperta da **test automatici locali** (mai affidata solo al prompt AI):
1. **Prezzo/moltiplicatore e sconti:** i divisori (`/10`, `/100`, `/1000`, `/10000`) vanno esclusivamente in `moltiplicatore` come inverso (`0.1`, `0.01`, `0.001`, `0.0001`). Il campo `sconti` vale `'0'` se vuoto/trattino oppure se coincide con un'aliquota IVA o un divisore `Prezzo/molt` privo di evidenza di sconto reale.
2. **Codice bobina:** solo numerico e univoco per riga articolo; ignorare e scartare codici imballo/collo/scatola con formato 2 lettere + numeri (es. `AB12345`).
3. **Tolleranza squadratura:** `0.05 EUR` tra totale righe calcolato e importo di riferimento, con precedenza rigorosa di `imponibile` su `totale_dichiarato`.
4. **Classificazione tipo documento:** nessun fallback automatico su `DDT` in assenza di chiari riferimenti di trasporto; in caso di dubbio classificare sempre come `DA_REVISIONARE`.
5. **Scrematura e ordinamento locale prima di Gemini Flash:** prima di qualsiasi invio a Gemini Flash via API eseguire sempre in locale:
   - controllo di integrità del file (non corrotto, non cifrato, non vuoto, entro limiti);
   - lettura locale a costo zero per file strutturati (FatturaPA XML/P7M);
   - deduplicazione hash SHA-256 (contro DB, intra-lotto e su sottogruppi/pagine);
   - filtro di pertinenza locale (senza scartare le scansioni prive di testo estraibile);
   - estrazione data preliminare e ordinamento cronologico dal più vecchio al più recente.

## 3. Architettura Modulare, Nomi, Versionamento e Sync 2 PC
6. **Struttura a reparti e nomi pertinenti:** il codice è organizzato in cartelle chiare (`backend/`, `frontend/`, `tests/`, `installer/`, `docs/`). Ogni file ha un nome pertinente alla propria funzione, **senza numero di versione nel nome file**, e resta piccolo e focalizzato (obiettivo: sotto ~350–400 righe per file).
7. **Versionamento progressivo da zero (`v0.1.0` → `v1.0.0`):**
   - La versione ufficiale vive in un unico punto (`backend/version.py`), letta automaticamente da server, UI, Sync e installer.
   - Ogni rilascio aggiorna `CHANGELOG.md` (in italiano chiaro) e viene salvato con un tag Git dedicato (`v0.1.0`, `v0.2.0`, ...).
8. **Separazione Codice vs Dati aziendali:** il codice risiede nella cartella applicativa; il database SQLite locale, i PDF/XML archiviati, i backup e le credenziali cifrate vivono sempre fuori dalla cartella codice (`%LOCALAPPDATA%\ArchivioDocumentiPro`).
9. **Sync sicuro tra 2 PC su reti diverse:**
   - Ogni PC lavora sempre sul proprio database locale SQLite (WAL), mai direttamente dentro Dropbox/OneDrive.
   - La cartella Sync scambia snapshot verificati, PDF/XML, regole, template e un `sync_manifest.json` con versione app, versione schema DB, dispositivo e timestamp per prevenire conflitti o disallineamenti tra PC.
   - Le chiavi API Gemini e le credenziali Email/PEC sono cifrate localmente con Windows DPAPI e **mai** esportate nella cartella Sync.
10. **Migrazioni database sicure:** ogni evoluzione dello schema SQLite usa migrazioni numerate, idempotenti e precedute da backup automatico.
11. **UI/UX chiara, leggibile e multi-finestra:**
    - Navigazione a sidebar persistente con indirizzi URL dedicati per ogni sezione e singolo elemento (es. `/documenti/42`, `/cantieri/7`), con apertura immediata in nuova scheda/finestra (link reali + pulsante `↗`).
    - Filtri e stato vista indipendenti per ciascuna finestra aperta, ma sincronizzazione automatica in tempo reale tra finestre dello stesso PC (`BroadcastChannel`) su salvataggi, coda AI e tema Dark/Chiaro.
    - Banner ad alta evidenza (`⛔` per `DA_REVISIONARE`, `⚠️` per altri avvisi) con contrasto verificato sui temi Dark e Chiaro.
12. **Regola "a prova di imbecille" (*Poka-Yoke* — Anti-Errore Umano su tutto il programma):**
    - Impedire gli errori **prima** che accadano: disabilitare con spiegazione chiara i pulsanti incoerenti (es. divieto export verso gestionale di documenti ancora in `SQUADRATURA` o `DA_REVISIONARE`), blocchi anti-doppioni su caricamenti ed esportazioni, protezione anti-doppio clic.
    - Zero azioni distruttive o irreversibili senza paracadute: sempre conferma chiara in italiano + backup automatico o possibilità di ripristino.
    - Linguaggio 100% da ufficio nell'interfaccia finale (mai sigle o errori tecnici grezzi come `HTTP 500`, `JSON`, `SHA-256`, `Traceback`), flussi guidati `1 → 2 → 3` e verifica preventiva costante: *"cosa potrebbe cliccare per sbaglio una persona stanca alle 19:00 o al primo giorno senza aver letto il manuale?"*.
    - **Check `[✓]` attivo di default su tutto a livello generale:** in ogni lista di righe/articoli per import, export, gestionale, cantieri o magazzino, tutte le righe partono selezionate con evidenza discreta su omaggi/regali (`🎁 Prezzo 0`), imballi o spese accessorie, permettendo di togliere la spunta in 1 clic a qualsiasi riga indesiderata pur mantenendo sempre integro il documento originale nell'archivio storico.

## 4. Governance, Comunicazione e Sicurezza di Sviluppo
- **Regola di Onestà Tecnica (Zero Compiacenza):** ogni richiesta o idea dell'utente deve ricevere una valutazione seria, critica e basata sui fatti — mai condiscendente. Evitare elogi gratuiti: evidenziare sempre rischi, limiti, costi nascosti, controindicazioni o alternative tecnicamente superiori, anche dicendo apertamente quando una proposta è prematura o dannosa per la qualità del software.
- **Regola di Onestà di Spesa (Scelta Consapevole del Modello):** prima di avviare ogni nuovo blocco di sviluppo, segnalare sempre in modo franco quale livello di modello è più adatto (**Low** per fix/test/docs semplici, **Medium** per feature lineari, **High** per blocchi multi-file delicati, UI/CSS complessa, architettura e revisioni finali) e quando conviene riaprire la chat con un codice di ripartenza compatto, privilegiando la qualità finale e l'assenza di rifacimenti rispetto al risparmio miope sul singolo turno.
- **Profilo Non-Programmatore:** rispondi sempre in italiano chiaro, dettagliato e strutturato, spiegando il *perché* di ogni scelta tecnica con esempi pratici e senza dare nulla per scontato.
- **Flusso Standard Punto-per-Punto (per ogni nuova versione o ciclo di migliorie):**
  0. *Tagliando Note (Revisione obbligatoria tra versioni e almeno 1 volta al mese):* prima di aprire ogni nuova versione (`v0.2.0`, `v0.3.0`, ...), si revisionano tutte le voci di `docs/idee_e_promemoria.md` aggiornando **`Stato`** (`IN_SOSPESO` | `PREDISPOSTA` | `DA_AGGIORNARE` | `IN_SVILUPPO` | `COMPLETATA` | `RIMANDATA` | `SCARTATA`), **`Predisposizione`**, **`Target`** e **`Impatto / Rischio`** (`🟢 BASSO` | `🟡 MEDIO` | `🔴 ALTO / INCOMPATIBILE`), rigenerando il cruscotto di officina (`dev/cruscotto_note.py` → `dev/cruscotto_note.html`) per verificare incongruenze e scostamento rispetto a `docs/obiettivi_progetto.json`. Qualsiasi voce marcata **`🔴 ALTO / INCOMPATIBILE`** (o `DA_AGGIORNARE`) va analizzata preventivamente per decidere se predisporre subito i "tubi vuoti", isolarla o scartarla prima di toccare codice.
  1. *Scaletta concordata:* si definisce insieme l'elenco ordinato dei punti da analizzare (includendo eventuali predisposizioni emerse dal Tagliando Note).
  2. *Analisi un punto alla volta (sola-diagnosi):* per ciascun punto si presenta *Stato attuale → Proposte di miglioramento → Domande mirate* fino a raggiungere la **quadratura definitiva** prima di passare al punto successivo.
  3. *Check Specchio pre-Specifica (tracciabilità 1-a-1):* prima di chiedere `AUTORIZZO` su una nuova Specifica/Coda, presentare sempre una tabella compatta **Cosa hai segnalato → Come l'ho interpretato & soluzione → Dove va (`ID` / backlog) → Eventuali punti aperti**, ricontrollando messaggio per messaggio che nulla sia andato perso o frainteso.
  4. *Specifica & Coda:* a quadrature e Check Specchio conclusi, le decisioni vengono consolidate in `docs/specifica_vX.Y.Z.md` e trasformate in task in `CODA_LAVORI.md` (aggiornando `dev/cruscotto_note.py`).
  5. *Branch, Backup & Sviluppo solo dopo `AUTORIZZO`:* prima di scrivere codice si crea il branch dedicato e i backup/checkpoint di sicurezza, poi si sviluppa e si valida con test automatici.
- **Modalità sola-diagnosi e Gate `AUTORIZZO`:** nessuna modifica su disco o scrittura di file senza un messaggio utente contenente `AUTORIZZO` seguito dai `filepath` o dagli `ID` di coda approvati. Durante analisi, diagnosi e progettazione è vietato modificare file applicativi.
- **Comando rapido `Promemoria` (unica eccezione fluida al gate per sole note):** quando l'utente inizia un messaggio con `Promemoria` (es. `Promemoria: ...` o `Promemoria per <progetto/versione>: ...`), l'assistente analizza brevemente l'idea, la categorizza e la salva direttamente senza chiedere un secondo `AUTORIZZO`:
  - **senza progetto specifico / nuovo modulo futuro** → nella categoria adatta di `docs/idee_e_promemoria.md`;
  - **con progetto, modulo o versione specifica** → direttamente nelle note da analizzare di quel progetto/specifica (es. `docs/specifica_vX.Y.Z.md`).
  *(Questa eccezione vale **esclusivamente** per annotare promemoria in `docs/idee_e_promemoria.md` o nelle note di progetto; per codice, script, configurazioni o documenti tecnici resta obbligatorio `AUTORIZZO`.)*
- **Branch dedicati e Backup automatici nel flusso:**
  - *Protezione codice (Git):* ogni nuova versione o ciclo di migliorie (es. `v0.1.1`, `v0.2.0`) parte aprendo un **branch Git dedicato** dal punto stabile precedente, salva un commit pulito prima e dopo ogni blocco di lavoro e chiude con un tag di versione solo a test verdi.
  - *Protezione dati (SQLite):* prima di ogni migrazione schema, import Sync o reset database viene sempre generato un backup automatico consistente nella cartella dati locale (`backups/`).
- **Registro di coda a stati (`CODA_LAVORI.md`):** ogni intervento pianificato è tracciato con `ID`, `Versione`, `File/Modulo`, `Descrizione`, `Dipendenze` e `Stato` (`IN_CODA` | `APPROVATO` | `FATTO` | `RIFIUTATO`).
- **Rete di sicurezza automatica & Blocco di Avanzamento (*Quality Gate* ferreo):** nessun task applicativo può passare a `FATTO` senza aver eseguito e superato i test automatici locali (veloci e gratuiti, senza chiamate API reali). Inoltre **è vietato avviare lo sviluppo di una nuova versione (`v0.2.0`, `v0.3.0`, ...) finché TUTTI i test della versione precedente — sia automatici (`tests/`) sia reali applicabili in `docs/piano_collaudo_reale.md` — non risultano 100% `✅ PASS` con verbale registrato** (zero debiti tecnici trascinati tra versioni).
- **Routine Apertura/Chiusura Sessione & Doppio Controllo (Occhio Esterno):**
  - *Prima apertura del giorno (`apri sessione`):* dopo l'allineamento Git/ambiente/test, mostrare sempre un breve **Promemoria Obiettivo del Giorno** confrontato con la tabella di marcia Beta (`COM-07`) per mantenere il passo di sviluppo.
  - *Chiusura serale (`chiudi sessione`):* al termine dei controlli e del push su GitHub, chiedere sempre se l'utente desidera affidare un **lavoro notturno di ricerca/approfondimento** (sola lettura / zero modifiche ai file di progetto, salvo esplicito `AUTORIZZO`).
  - *Principio del Doppio Controllo (chi costruisce ≠ chi controlla):* prima di ogni rilascio principale (`v0.2.0`, `v0.3.0`, ..., `v1.0.0`), affiancare a test automatici, `Ruff`, `pip-audit` e collaudo reale una revisione *Avvocato del Diavolo* eseguita da un subagent indipendente in contesto fresco (`COM-21`), prevedendo un audit umano esterno (Senior Developer/Security + Avvocato IT) prima di Beta esterna e vendita.
- **Regola Script Windows (`.bat` / `.cmd`) e Installer Antivirus-Safe:** in tutti gli script batch Windows è vietato inserire parentesi `)` non escapate o testi descrittivi dentro blocchi `if (...)` multilinea (causa di chiusura immediata della finestra CMD); usare sempre salti puliti (`goto :ETICHETTA`) o subroutine (`call :SUB`), verificare Python con comando reale (`python --version` / fallback `py -3`) e mantenere attivo il test automatico `tests/test_windows_batch_safety.py`. Inoltre è **severamente vietato** creare installer `.cmd`/`.bat` auto-estraenti con blocchi codificati o script inline (triggerano falsi positivi euristici su antivirus come Kaspersky): usare esclusivamente **Inno Setup (`.exe`)** tramite `installer/build_installer.ps1` e `installer/archivio_setup.iss`.
- **Integrità dei file su disco e chiarezza in chat:** nei file salvati su disco sono severamente vietati segnaposto o omissioni (es. `# ... resto del codice`). In chat si presenta un riepilogo chiaro in italiano di cosa è cambiato, dove e perché (lasciando a Git il diff completo), mostrando codice solo quando utile o richiesto.
- **Postazioni di lavoro speculari (PC Casa ↔ PC Ufficio):** le due postazioni di sviluppo devono restare allineate negli stessi strumenti (`.venv` con `requirements.txt`, `pytest`, `ruff`, `pip-audit`, Git, **Inno Setup 6**). Ogni volta che su una postazione manca un software o una dipendenza di sviluppo, l'assistente lo segnala subito e si procede all'installazione per mantenere i due ambienti speculari.
