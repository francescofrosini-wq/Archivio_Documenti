# Piano B — Continuità del Revisore Esterno (Zero Console)

> **Quando si usa:** se Antigravity non offre più altri modelli per fare da revisore indipendente rispetto a chi ha scritto il codice.
> **Principio:** la separazione tra *chi costruisce* e *chi controlla* resta obbligatoria anche senza il cambio modello integrato. Questa guida è scritta in linguaggio da ufficio: **non richiede mai di aprire il terminale o scrivere comandi manuali**.

---

## Ordine di scelta (da `a` a `c`)

### Opzione (a) — Gemini in una chat separata `XHigh` *(scelta preferita)*
Se resta disponibile almeno la scelta del livello di ragionamento:
1. Lascia aperta la chat in cui hai sviluppato e **apri una chat nuova** su questo progetto.
2. Imposta il modello sul livello **`XHigh`** (massima attenzione).
3. Scrivi come **prima riga** del messaggio:
   ```text
   RUOLO REVISORE
   ```
   Poi incolla in parole semplici cosa deve controllare (o quali criteri d'ufficio trasformare in test di accettazione).
4. L'assistente risponderà iniziando con **`Ruolo: REVISORE`**, lavorerà in sola verifica sui file reali del PC e preparerà i test in `tests/accettazione/` o la ricevuta in `docs/revisioni/` (chiedendoti **`AUTORIZZO`** prima di salvarli).

---

### Opzione (b) — Claude o ChatGPT via web collegati a GitHub in sola lettura
Se su Antigravity non è possibile usare un modello o una revisione separata affidabile:
1. Assicurati che le modifiche da controllare siano già salvate su GitHub (tramite il normale lavoro nella chat di sviluppo).
2. Apri dal browser **Claude** o **ChatGPT** con il collegamento al repository GitHub in **sola lettura** (oppure carica/allega i soli file indicati dalla chat di sviluppo, mai dati aziendali reali o password).
3. Scrivi come **prima riga** del messaggio:
   ```text
   RUOLO REVISORE
   ```
   Chiedendo di:
   - verificare i file reali letti dal repository e restituire il verdetto (`VERIFICATO` / `NON VERIFICATO` / `NON VERIFICABILE DA QUI`) a elenchi;
   - quando servono i test di accettazione, consegnarli **come file pronti da scaricare** (senza pezzi tagliati).
4. **Come inserire i file sul PC senza usare la console:**
   - Prendi il file ricevuto dal revisore (es. `test_nome_blocco.py`).
   - **Trascinalo** con il mouse direttamente dentro la cartella **`tests/accettazione/`** del progetto (in Esplora File di Windows o nel pannello file a sinistra di Antigravity).
   - Torna nella chat di sviluppo e chiedi di eseguire i test: sarà l'assistente di sviluppo a lanciare la verifica automatica e a mostrarti lo scontrino verde o rosso.

---

### Opzione (c) — Revisore umano (collaudo guidato + eventuale esperto esterno)
Se nessuno strumento esterno può collegarsi o non è disponibile:
1. **Verifica pratica in ufficio (tu in prima persona):**
   - Chiedi all'assistente di sviluppo di elencare **3–5 prove concrete cliccabili nell'app** (cosa cliccare, che messaggio o blocco deve apparire, cosa *non* deve succedere).
   - Annota esito positivo o anomalia: l'assistente trasforma ogni segnalazione in test automatico prima di andare avanti.
2. **Revisione tecnica esterna (per rilasci, sicurezza, cifratura e sync):**
   - Coinvolgi un programmatore o consulente sicurezza di fiducia prima di distribuire ai clienti (Livello 2 previsto in [flusso_rilascio_e_sessioni.md](flusso_rilascio_e_sessioni.md)).

---

## Promemoria rapido (da ricordare sempre)
- **Mai** passare al revisore esterno database aziendali reali, file con chiavi API, password o la cartella Sync di lavoro.
- Se un test in `tests/accettazione/` resta rosso, **non** si modifica il test di nascosto: ci si ferma e si chiede all'utente come procedere.
