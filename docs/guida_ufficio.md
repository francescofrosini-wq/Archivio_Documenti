# Guida Operativa Ufficio — Archivio Documenti Pro

Questa guida spiega in modo semplice come installare, aggiornare, usare su più finestre e sincronizzare **Archivio Documenti Pro** su **2 PC non collegati alla stessa rete**.

---

## 1. Installazione e Aggiornamento (Un Solo File)

1. Copia il file unico `Installa_ArchivioDocumentiPro_vX.Y.Z.cmd` sul PC (puoi metterlo nella tua cartella Dropbox / OneDrive / Google Drive per averlo pronto su entrambi i PC).
2. Fai **doppio clic** sul file:
   - installa (o aggiorna) il programma nella cartella `%LOCALAPPDATA%\ArchivioDocumentiPro_App`;
   - crea automaticamente l'ambiente Python dedicato e installa le dipendenze;
   - crea il collegamento **Archivio Documenti Pro** sul Desktop.
3. **Sicurezza dati:** l'aggiornamento **non tocca mai** il tuo archivio, il database SQLite, i PDF archiviati, i backup o la tua API Key Gemini, che vivono sempre separati in `%LOCALAPPDATA%\ArchivioDocumentiPro`.

---

## 2. Configurazione Iniziale su Ciascuno dei 2 PC

Avvia **Archivio Documenti Pro** dal Desktop (si apre automaticamente il browser su `http://127.0.0.1:8765/documenti`), poi apri **⚙️ Impostazioni & Sync**:

1. **API Key Gemini:** incolla la tua chiave Google Gemini e premi **Salva API Key**. Viene cifrata localmente con **Windows DPAPI** ed è legata solo a quel PC (non passa mai sul cloud). Ripeti questo passaggio una sola volta sul secondo PC.
2. **Profilo Azienda:** inserisci Ragione Sociale, Partita IVA e clicca **✨ Genera alias**, poi salva.
3. **Cartella Sync 2 PC:** incolla il percorso della cartella condivisa sul cloud (es. `C:\Users\Nome\Dropbox\ArchivioDocumenti_Sync` oppure OneDrive/Google Drive) e premi **Salva percorso**.

---

## 3. Lavoro Quotidiano e Finestre Multiple

- **Caricamento multiplo PDF (`📥 Ingresso & Coda`):**
  - Puoi selezionare o trascinare **tanti PDF insieme** da qualsiasi schermata.
  - Il programma controlla prima tutto **in locale a costo zero**: blocca file corrotti o protetti da password, salta i doppioni (SHA-256), scarta testi non pertinenti (preservando sempre le scansioni), ordina cronologicamente dal documento più vecchio al più recente e invia a Gemini Flash solo ciò che serve.
- **Lavoro su più finestre / più monitor:**
  - Clicca sul tastino **`↗`** accanto a qualsiasi voce del menu a sinistra (o accanto a qualsiasi documento in elenco / riconciliazione) per aprirlo in una nuova scheda o finestra del browser.
  - Puoi tenere **filtri diversi** su ciascuna finestra.
  - Quando salvi una modifica o cambi tema Chiaro/Scuro in una finestra, tutte le altre finestre aperte sullo stesso PC si aggiornano automaticamente.
- **Revisione rapida:**
  - I documenti `DA_REVISIONARE` o in `SQUADRATURA` aprono automaticamente il PDF affiancato alla tabella righe, con il banner rosso (`⛔`) o giallo (`⚠️`) in cima e il tasto rapido `Ctrl+S` per salvare.

---

## 4. Sincronizzazione Sicura tra i 2 PC (Reti Diverse)

- **Quando finisci di lavorare su PC 1:** apri **⚙️ Impostazioni & Sync** e premi **⬆️ Esporta verso Sync**. Attendi qualche secondo che Dropbox/OneDrive/Google Drive completi il caricamento.
- **Quando inizi a lavorare su PC 2:** il programma controlla automaticamente la cartella Sync all'avvio. Se trova novità da PC 1 mostra una barra di avviso in alto: clicca **Apri Sync** e premi **⬇️ Importa da Sync**.
- **Protezioni automatiche incluse:**
  - Backup locale automatico prima di ogni import/export.
  - Controllo integrità `SHA-256` (blocca l'import se il cloud sta ancora scaricando il file).
  - Controllo versione (se PC 1 è su una versione più nuova, PC 2 ti avvisa di lanciare prima il nuovo installer).
  - Le chiavi API e le password Email/PEC locali di ciascun PC non vengono mai sovrascritte né caricate sul cloud.

---

## 5. Lucchetto `🔒`, Annulla (`↩ Undo`) e Scorciatoie Rapide

| Funzione / Azione | Quando si usa | Come si attiva (Mouse / Tastiera) | Effetto & Paracadute |
| :--- | :--- | :--- | :--- |
| **Chiusura documento (`🔒`)** | A revisione finita, dopo aver corretto e accettato eventuali note/mancanze | Bottone `🔒 Salva e chiudi` · `Ctrl+Enter` | Salva data/ora chiusura, rende campi e righe sola lettura e blocca modifiche/fusioni accidentali |
| **Sblocco modifica (`🔓`)** | Per ritoccare un documento chiuso (o Impostazioni critiche / Regole) | Bottone `🔓 Sblocca` · `F2` o `Shift+F11` | Riabilita la modifica con cornice di avviso e tasti `↩ Annulla` / `🔒 Salva e chiudi` |
| **Salva senza chiudere** | Salvataggio intermedio mentre lavori | Bottone `💾 Salva` · `Ctrl+S` | Crea prima uno snapshot automatico (Liv. 2), poi salva lasciando aperto |
| **Undo Liv. 1 (in scheda)** | Hai cancellato una riga o scritto un numero sbagliato prima di salvare | Bottone `↩ Annulla` · `Ctrl+Z` | Ripristina istantaneamente i valori dell'ultimo salvataggio |
| **Undo Liv. 2 (versioni prec.)** | Vuoi tornare indietro dopo `Salva`, `Rielabora` o `Unisci` | Menu `Azioni ▾` → `↩ Ripristina versione precedente` | Ripristina una delle ultime 10 versioni salvate automaticamente |
| **Undo Liv. 3 (Cestino)** | Hai eliminato un documento per sbaglio | Sezione **Cestino** → `↩ Ripristina` | Nessuna eliminazione definitiva al primo clic; svuotamento solo con doppia conferma |
| **Documento prec. / succ.** | Scorrere i documenti uno dopo l'altro | `◀ Prec.` (`Alt+←`, decrementa ID) / `Succ. ▶` (`Alt+→`, incrementa ID) | Avvisa se ci sono modifiche non salvate; mantiene memorizzato lo stato `◫ PDF` |
| **Affianca / Inverti PDF** | Vedere PDF e righe alla stessa altezza | Bottone `◫ PDF` (`Alt+P`) · `⇄ Inverti PDF` · `✕` | Sposta il PDF a sinistra o destra con 1 clic |
| **Zoom, Manina & Rotazione PDF** | Leggere cifre piccole o scansioni storte | `Ctrl + Rotella` (zoom) · clic premuto (`✋`) · `↻ 90°` | Viewer locale offline identico su Edge, Chrome e Firefox |
