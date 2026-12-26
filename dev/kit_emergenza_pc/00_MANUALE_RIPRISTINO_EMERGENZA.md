# Manuale di Ripristino di Emergenza (Disaster Recovery) — Postazione di Sviluppo `C:\Sviluppo`

> **Quando si usa questa guida:** PC nuovo, PC rotto, PC rubato, PC formattato oppure emergenza virus/ransomware.
> **Obiettivo:** tornare operativo al **100%** su codice, ambiente di sviluppo e dati aziendali in **30–60 minuti**, senza ricordare nulla a memoria.
> **Regola di sicurezza:** in questo file **NON** vanno mai scritte password, API Key o codici 2FA. Tutte le credenziali vivono dentro **RoboForm**.

---

## Dove deve essere conservato questo Kit (`Kit_Emergenza_PC`)

Per evitare il problema dell'*"uovo e della gallina"* (su un PC vergine Git non è ancora installato!), questo kit deve vivere sempre in **3 posti**:
1. **Sorgente versionata:** `C:\Sviluppo\Archivio_Documenti\dev\kit_emergenza_pc\` *(aggiornata su GitHub, sempre esclusa dall'installer dei clienti)*.
2. **Copia pronta su Dropbox Business:** es. `Dropbox\Kit_Emergenza_PC\` *(accessibile dal browser su un PC vergine prima ancora di installare Git)*.
3. **Copia scollegata su Chiavetta USB di emergenza** *(e in futuro anche sul **NAS**)* tramite lo script `03_backup_emergenza.bat`.

---

## Parte 1 — Ricostruzione di un PC Windows Vergine (Passo dopo Passo)

Segui questi **6 passi nell'ordine esatto**:

### Passo 1 — Avvia lo script di installazione software (`01_installa_software.ps1`)
1. Copia questa cartella `Kit_Emergenza_PC` sul Desktop del PC nuovo (dalla chiavetta USB o scaricandola dal sito web di Dropbox).
2. Apri **PowerShell** (tasto Start → scrivi `PowerShell` → Invio) e lancia:
   ```powershell
   powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Desktop\Kit_Emergenza_PC\01_installa_software.ps1"
   ```
3. Lo script installa automaticamente tramite **`winget`**:
   - **RoboForm** *(Password Manager — primo strumento da aprire!)*
   - **Dropbox** *(Client Sync per Dropbox Business)*
   - **Python 3.14** *(runtime di sviluppo e app)*
   - **Git per Windows** *(controlla e aggiunge automaticamente `C:\Program Files\Git\cmd` al `PATH`)*
   - **Google Chrome** *(browser consigliato per l'interfaccia web locale)*
4. Alla fine lo script configura `git config --global` e ti apre la pagina ufficiale di **Google Antigravity** (`https://antigravity.google/`): scaricalo e installalo.
5. **IMPORTANTE:** al termine chiudi tutte le finestre di PowerShell e riaprile (oppure riavvia il PC), così Windows carica il nuovo `PATH` di sistema.

*(Se un domani serve installare a mano senza `winget`: per Python spunta sempre **`[✓] Add python.exe to PATH`**; per Git scegli sempre **`Git from the command line and also from 3rd-party software`**.)*

---

### Passo 2 — Mappa Login in Ordine Esatto (zero segreti scritti qui)

Fai i login **in questo ordine preciso**, usando **RoboForm** per tutte le password:

| Ordine | Servizio | A cosa serve | Note importanti |
| :---: | :--- | :--- | :--- |
| **#0** | **RoboForm** | Sblocca tutte le tue password, API Key e codici di recupero 2FA | App Windows + estensione Chrome |
| **#1** | **Dropbox Business** | Sincronizza la cartella aziendale `Sync` (database + PDF) e `Kit_Emergenza_PC` | Attendi che completi il download della cartella Sync |
| **#2** | **Account Google** | Accesso a **Google Antigravity** e **Google AI Studio** | Su AI Studio puoi recuperare o rigenerare la **API Key Gemini** (e revocare quella di un PC rubato!) |
| **#3** | **GitHub** (`francescofrosini-wq`) | Scarica il codice privato in `C:\Sviluppo` | Il login si apre nel browser al primo `git clone` tramite Git Credential Manager |
| **#4** | **Email / PEC** *(da v0.2.0)* | Scarico automatico allegati fatture/DDT | Solo parametri IMAP + password salvati in RoboForm (cifrati DPAPI nell'app) |

> **Promemoria RoboForm:** verifica una volta sola di aver salvato dentro RoboForm anche i **codici di recupero 2FA** di Google, GitHub e Dropbox Business, e di aver verificato la funzione di accesso/recupero di RoboForm.

---

### Passo 3 — Ricostruisci `C:\Sviluppo` e tutti i progetti in 1 clic
1. Fai doppio clic su **`02_ricostruisci_progetti.bat`**.
2. Lo script crea `C:\Sviluppo` (fuori da Dropbox/OneDrive!), scarica il repository **`Archivio_Documenti`** sul branch `sviluppo-v0`, scarica tutti i tag Git e lancia automaticamente **`dev\prepara_postazione.bat`**:
   - crea `.venv` isolato;
   - installa le versioni esatte congelate da **`requirements.lock.txt`** *(ambiente identico al 100%)*;
   - esegue tutti i test automatici, il controllo qualità Ruff e il controllo licenze commerciali (zero GPL/AGPL).
3. Attendi il messaggio **`[OK] POSTAZIONE PRONTA AL 100%!`**.

*(Caso estremo: se GitHub non fosse raggiungibile, puoi ripristinare il codice direttamente dal file `Archivio_Documenti_codice_completo.bundle` presente sulla chiavetta USB con `git clone Archivio_Documenti_codice_completo.bundle C:\Sviluppo\Archivio_Documenti`.)*

---

### Passo 4 — Checklist Configurazione Google Antigravity
Apri **Google Antigravity** e spunta questi 5 passaggi:
- [ ] Accedi con il tuo account Google.
- [ ] Apri la cartella **`C:\Sviluppo\Archivio_Documenti`** *(carica automaticamente `GEMINI.md`, quindi tutte le regole operative si ripristinano da sole!)*.
- [ ] Scegli il modello di ragionamento preferito.
- [ ] Regola tema/leggibilità in **Settings → Appearance** e usa **`Ctrl` + `+`** se vuoi ingrandire il testo della chat.
- [ ] Verifica le preferenze Sandbox / Permessi terminale. *(Nessun plugin MCP esterno richiesto oggi: la postazione resta leggera.)*

---

### Passo 5 — Ripristina i Dati Aziendali nell'App
1. Avvia l'app reale con doppio clic su **`C:\Sviluppo\Archivio_Documenti\avvia.bat`** (`http://127.0.0.1:8765/documenti`).
2. Vai in **Impostazioni & Sync**:
   - Incolla la **API Key Gemini** (da RoboForm o Google AI Studio) e premi **Salva API Key** *(cifrata localmente DPAPI su questo PC)*.
   - Imposta il percorso della cartella Sync dentro **Dropbox Business** e premi **Salva percorso**.
   - Premi **Importa da Sync** per caricare tutto lo storico (database, PDF, regole, template).
3. Per prove sicure usa sempre **`dev\avvia_dev.bat`** (porta `8766`, database separato `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV`).

---

### Passo 6 — Verifiche di Sicurezza (da fare una volta sola e ricontrollare 1 volta l'anno)
- [ ] Su GitHub, verificare che il repository `Archivio_Documenti` mostri l'etichetta **Private** (mai Public!).
- [ ] Su GitHub → *Settings → Branches*, verificare che **`main`** sia il branch predefinito.
- [ ] **Autenticazione a 2 fattori (2FA)** attiva (con app Authenticator) su **GitHub**, **Google**, **Dropbox Business** e **RoboForm**, con codici di recupero salvati in RoboForm.
- [ ] **Cifratura disco BitLocker** attiva su entrambi i PC Windows (protezione in caso di furto/smarrimento PC).
- [ ] **Tetto di spesa / avviso budget mensile** impostato su Google Cloud / AI Studio per la API Key Gemini (es. avviso a 10 € / limite a 25 €).
- [ ] Su **Dropbox Business**, verificare la cronologia versioni attiva (**180 giorni**) e sapere dov'è **Dropbox Rewind** (menu `...` sulla cartella nel sito Dropbox → *Riavvolgi questa cartella* in caso di ransomware o cancellazione accidentale).

---

## Parte 2 — Routine Backup 3-2-1 (Chiavetta USB Scollegata + Opzione NAS)

Anche se **Dropbox Business** protegge fino a 180 giorni con *Rewind*, avere una copia **scollegata da Internet** chiude il cerchio della regola **3-2-1** (3 copie, 2 supporti diversi, 1 copia offline).

### Promemoria Mensile (2 minuti con `03_backup_emergenza.bat`)
1. Collega la **Chiavetta USB di emergenza** (tenuta normalmente scollegata in cassetto/cassaforte).
2. Fai doppio clic su **`C:\Sviluppo\Archivio_Documenti\dev\kit_emergenza_pc\03_backup_emergenza.bat`**.
3. Scegli **`[1] Backup offline su Chiavetta USB / Disco esterno`**: salva in una cartella datata:
   - copia aggiornata del `Kit_Emergenza_PC`;
   - copia completa della cartella Sync Dropbox (DB + PDF/XML);
   - archivio offline completo di Git (`Archivio_Documenti_codice_completo.bundle`).
4. **Scollega fisicamente la chiavetta USB** e riponila al sicuro!

### Opzione NAS (quando aggiornerai il tuo NAS)
- Nello stesso script **`03_backup_emergenza.bat`**, scegli **`[2] Backup su NAS di rete`** e inserisci il percorso di rete del NAS (es. `\\NAS\Backup\Archivio_Documenti`): esegue lo stesso salvataggio datato completo (Kit + Dati Sync + `git bundle`).
- Ogni volta che aggiorniamo questo kit, usa anche l'opzione **`[3]`** per aggiornare la copia dentro **Dropbox Business**.

---

## Parte 3 — Inventario Progetti in `C:\Sviluppo`

| # | Cartella locale | Repository GitHub | Branch attivo | Porte (Reale / DEV) | Note |
| :-: | :--- | :--- | :--- | :---: | :--- |
| **1** | `C:\Sviluppo\Archivio_Documenti` | `https://github.com/francescofrosini-wq/Archivio_Documenti.git` *(Privato)* | `sviluppo-v0` *(stabile: `main`)* | `8765` / `8766` | Base modulare: i futuri moduli si agganciano qui |

*(Quando nascerà un progetto separato, aggiungi una riga qui e in `02_ricostruisci_progetti.bat`.)*
