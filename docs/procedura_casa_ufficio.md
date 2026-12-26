# Procedura Completa: Installazione in Ufficio e Continuità Casa ↔ Ufficio

Questa guida spiega passo dopo passo (senza dare nulla per scontato) come:
1. **Installare da zero tutto l'ambiente di sviluppo e lavoro sul PC dell'ufficio**;
2. **Riprendere esattamente la stessa sessione di lavoro tra Casa e Ufficio** con Antigravity e GitHub;
3. **Tenere sincronizzati i dati aziendali** (archivio documenti, PDF, regole, template) tra i 2 PC su reti diverse.

> **Concetto chiave da ricordare sempre:**
> - **GitHub (`git pull` / `git push`)** sincronizza il **CODICE** del programma, le regole (`GEMINI.md`), la coda (`CODA_LAVORI.md`) e gli appunti/specifiche (`docs/specifica_vX.Y.Z.md`).
> - **La cartella Sync (Dropbox / OneDrive / Google Drive)** sincronizza i **DATI AZIENDALI** (database documenti, PDF archiviati, regole, template).
> - **Le chiavi segrete** (API Key Gemini e future password Email/PEC) sono cifrate con Windows **DPAPI** e restano legate al singolo PC: vanno inserite **una sola volta** su ciascun PC.

---

## Parte 1 — Prima Installazione Completa sul PC dell'Ufficio (da fare una volta sola)

### 1.1 Installare i 3 programmi base sul PC dell'ufficio
1. **Python 3.12 (o 3.11+):**
   - Scaricalo da `https://www.python.org/downloads/windows/`
   - **PASSAGGIO FONDAMENTALE:** nella prima schermata dell'installer, spunta la casella in basso **`[✓] Add python.exe to PATH`**, poi clicca *Install Now*.
2. **Git per Windows:**
   - Scaricalo da `https://git-scm.com/download/win`
   - Avvia l'installer lasciando tutte le opzioni predefinite (*Next → Next → Install*). Include **Git Credential Manager**, così al primo accesso ti farà fare il login a GitHub comodamente dal browser.
3. **Google Antigravity:**
   - Installa Antigravity sul PC dell'ufficio e accedi con il tuo stesso account Google usato a casa.

### 1.2 Verificare che Python e Git siano pronti
Apri **PowerShell** (tasto Windows → scrivi `PowerShell` → Invio) e lancia:
```powershell
python --version
git --version
```
Se entrambi rispondono con un numero di versione (es. `Python 3.12.x` e `git version 2.x`), è tutto pronto!

### 1.3 Scaricare il progetto da GitHub sul PC dell'ufficio
Decidi dove mettere la cartella del progetto (es. sul Desktop come a casa) e lancia questi comandi in PowerShell:
```powershell
cd "$env:USERPROFILE\Desktop"
git clone -b sviluppo-v0 https://github.com/francescofrosini-wq/Archivio_Documenti.git
cd Archivio_Documenti
git fetch --all --tags
```
*(Al primo comando `git clone`, se il repository su GitHub è privato, si aprirà una finestrina del browser per accedere al tuo account GitHub: conferma e il download parte subito.)*

Imposta il tuo nome ed email su Git anche in ufficio (una volta sola, così i commit risultano firmati da te):
```powershell
git config user.name "Francesco"
git config user.email "francescofrosini@gmail.com"
```

### 1.4 Installare le librerie Python del programma
Restando nella cartella `Archivio_Documenti` in PowerShell:
```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 1.5 Verificare che tutto funzioni con i test automatici (gratis, zero API)
```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```
Se vedi **`OK`** alla fine (16 test superati in ~1–2 secondi), il PC dell'ufficio è configurato al 100%!

### 1.6 Avviare il programma e fare la configurazione iniziale (una volta sola)
1. Fai doppio clic su **`avvia.bat`** dentro `Archivio_Documenti` (oppure usa il file unico `Installa_ArchivioDocumentiPro_v0.1.0.cmd` se vuoi l'icona fissa sul Desktop).
2. Nel browser si apre `http://127.0.0.1:8765/documenti`.
3. Apri **⚙️ Impostazioni & Sync** nella barra laterale sinistra:
   - Inserisci la tua **API Key Gemini** e premi **Salva API Key** *(cifrata localmente DPAPI su questo PC)*.
   - Imposta il percorso della **Cartella Sync condivisa** sul PC dell'ufficio (es. `C:\Users\...\Dropbox\ArchivioDocumenti_Sync` o OneDrive/Google Drive) e premi **Salva percorso**.
   - Se a casa hai già esportato i dati, premi **⬇️ Importa da Sync** per allineare subito archivio, PDF, profilo azienda, regole e template!

---

## Parte 2 — Routine Giornaliera: Passare da Casa → Ufficio (e da Ufficio → Casa)

### Quando FINISCI di lavorare sul PC attuale (es. Casa prima di andare in Ufficio)
1. **Dati dell'app (se hai archiviato/modificato documenti):**
   - Nell'app web vai su **⚙️ Impostazioni & Sync** → premi **⬆️ Esporta verso Sync**.
   - Attendi qualche secondo che l'icona di Dropbox / OneDrive / Google Drive termini il caricamento.
2. **Sviluppo & Sessione Antigravity:**
   - Prima di chiudere la chat, chiedi ad Antigravity:
     > *"Aggiorna lo stato nel file `docs/specifica_vX.Y.Z.md`, fai commit e push su GitHub del branch corrente e dei tag."*
   - Oppure da PowerShell nella cartella del progetto:
     ```powershell
     git status
     git push origin HEAD --tags
     ```

### Quando ARRIVI sull'altro PC (es. Ufficio)
1. **Aggiorna il codice e gli appunti da GitHub** (apri PowerShell in `Archivio_Documenti` oppure fallo fare ad Antigravity):
   ```powershell
   git fetch --all --tags
   git checkout sviluppo-v0
   git pull origin sviluppo-v0
   ```
   *(Se stai lavorando su un branch dedicato, es. `feat/v0.1.1`, usa quel nome al posto di `sviluppo-v0`.)*
2. **Aggiorna eventuali nuove librerie (solo se `requirements.txt` è cambiato):**
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. **Dati dell'app (se avevi esportato dall'altro PC):**
   - Avvia l'app: se ci sono novità nella cartella Sync comparirà automaticamente la barra gialla in alto → clicca **Apri Sync** → **⬇️ Importa da Sync**.
4. **Riprendi la sessione in Antigravity senza perdere il filo:**
   - Apri la cartella `Archivio_Documenti` in Antigravity.
   - Apri una nuova chat e incolla questo messaggio pronto:
     > `Leggi @GEMINI.md, @CODA_LAVORI.md e @docs/specifica_v0.1.1.md. Dimmi a che punto siamo rimasti e riprendiamo esattamente da lì.`

---

## Parte 3 — Risoluzione Rapida dei 3 Imprevisti Più Comuni

1. **`python` non è riconosciuto in PowerShell:**
   - Rilancia l'installer di Python → *Modify* → assicurati di spuntare **`Add Python to environment variables (PATH)`**, poi chiudi e riapri PowerShell.
2. **Git chiede login o dà errore autenticazione su GitHub:**
   - Su Windows lancia `git pull` da PowerShell (non in finestra nascosta): si aprirà la finestra blu di **GitHub Credential Manager** per autenticarti col browser.
3. **Ho modificato un file su PC 2 dimenticandomi di fare `git pull` prima:**
   - Nessun panico! Chiedi ad Antigravity: *"Controlla `git status` e allineami con `origin/sviluppo-v0` senza perdere le mie modifiche"*: grazie a Git non si perde mai nulla.
