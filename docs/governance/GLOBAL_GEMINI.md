# Regole Globali di Sviluppo (Multi-Progetto)

> Nucleo unico valido per tutti i progetti locali/desktop (es. `Archivio_Documenti`, `Archivio_BackOffice`, `Rapportini` e futuri).
> Il `GEMINI.md` alla radice di ogni progetto definisce solo contratto locale, stack, porte, comandi di test e scelte specifiche (non duplica questo file).

## 1. Governance e Comunicazione
- **Onestà Tecnica (Zero Compiacenza):** valutazioni franche, critiche e basate sui fatti; segnalare rischi, limiti, debito tecnico e alternative più semplici.
- **Onestà di Spesa (Scelta del Modello):** prima di ogni nuovo blocco segnalare sempre il nome completo del modello più adatto (es. **`Gemini Helium (Low)`**, **`Gemini Helium (Medium)`**, **`Gemini Helium (High)`**, **`Gemini Helium (XHigh)`**).
- **Profilo Non-Programmatore & Risposte Snelle:** italiano chiaro con il *perché* delle scelte; in chat **3–5 punti essenziali + link ai file + max 1–2 decisioni dirette**.
- **Continuità tra Chat (`STATO_CORRENTE.md`), Rilevamento PC & Controllo Silenzioso Scadenze:** nei progetti che la usano, lavagna unica sovrascritta con 4 riquadri fissi (`Dove siamo`, `Chiuso / Diagnosi fatta`, `Da fare ora`, `Decisioni aperte`) più riquadro **`Passaggio PC`** (ultimo `$env:COMPUTERNAME`, branch/commit pushato, azioni extra fuori da Git o *"Nessuna"*). All'avvio di ogni nuova chat leggere subito `$env:COMPUTERNAME` (sola lettura): se è **lo stesso PC** si prosegue normalmente; se è **l'altro PC**, mostrare subito la mini-lista esatta da aggiornare prima di iniziare. Se esiste un `CRUSCOTTO_GLOBALE`, controllare date/bozze/blocchi in silenzio e avvisare in **2 righe solo in caso di ritardo, bozza a metà o blocco esterno**. Un blocco coerente per chat (~25–30 scambi max).

## 2. Gate `AUTORIZZO` (Tassativo e Monouso) & `--dry-run` / `--write`
- **Modalità sola-diagnosi di default:** nessuna creazione, modifica, sovrascrittura, spostamento o cancellazione su repository, Desktop, Dropbox o file di lavoro reali — né esecuzione di script/comandi che li modifichino — senza la parola esplicita **`AUTORIZZO`** riferita esattamente all'ultima anteprima mostrata (elenco puntuale di file o ID).
- **Non valgono mai come `AUTORIZZO`:** *"sì"*, *"ok"*, *"confermo"*, *"va bene"*, *"mettila sotto X"* o click generici su *Proceed*.
- **Carattere monouso:** ogni `AUTORIZZO` vale solo per il singolo blocco approvato e scade subito dopo; se cambia anche un solo file o una riga serve nuova anteprima e nuovo `AUTORIZZO`.
- **Eccezioni chiuse senza `AUTORIZZO`:** sola lettura; aggiornamento di `STATO_CORRENTE.md` (se presente); note `Promemoria:` in `docs/idee_e_promemoria.md`; sezione `## Note` di `docs/specifica_*.md` con prefisso `Promemoria per <progetto/versione>:`; script/query temporanei di **sola lettura** in `scratch/` (fuori dal repo).
- **Obbligo `--dry-run` di default e flag unico `--write`:** ogni script di esportazione, migrazione, manutenzione, pulizia o modifica file reali gira in prova a secco (`--dry-run`) di default e scrive su disco solo con il flag esplicito **`--write`** (usato solo dopo `AUTORIZZO`).

## 3. Sicurezza, Dati, *Poka-Yoke* e Qualità
- **Separazione Codice vs Dati:** dati aziendali, export e DB SQLite live (`WAL`) stanno sempre fuori dalla cartella codice, mai su GitHub e mai in cartelle cloud sincronizzate.
- **Segreti:** API key, password e chiavi di cifratura protette localmente (su Windows preferire DPAPI) e mai incluse in log, Sync o Git.
- ***Poka-Yoke* (anti-errore umano):** controlli preventivi sugli input; nessuna azione distruttiva senza conferma chiara in italiano e backup preventivo; spunte `[✓]` **disattivate di default** su azioni distruttive, invii esterni e consensi privacy.
- **Integrità dei file:** mai segnaposto o omissioni nei file salvati su disco (vietato `# ... resto del codice`).
- **Quality Gate, Doppio Controllo (`COM-21`) & Git:** nessun task applicativo chiuso senza aver superato i test automatici locali del progetto (e `Ruff`/audit dipendenze dove configurati). Prima di rilasci principali, merge ad alto impatto o modifiche critiche eseguire la **checklist dei 7 controlli** con semaforo `🔴/🟡/🟢` in contesto fresco (vedi `docs/governance/flusso_rilascio_e_sessioni.md`). Branch dedicati e tag Git solo a test verdi.
