# Manuale di Ripristino di Emergenza (Disaster Recovery 100% Offline) — `C:\Sviluppo`

> **Quando si usa questa guida:** PC nuovo, PC rotto, PC rubato, PC formattato, emergenza ransomware oppure **blocco/indisponibilità di GitHub**.
> **Obiettivo:** tornare operativo al **100%** (sia sull'app sia sull'intera postazione di sviluppo, identica al singolo pacchetto) in **30–60 minuti**, anche **senza GitHub e a Wi-Fi spento**.
> **Regola di sicurezza:** in questo file **NON** vanno mai scritte password, API Key, chiavi private o codici 2FA.

---

## 1. La Cassaforte Unica a 7 Cartelle (`_ARCHIVIO_SVILUPPO_PROGETTO`)

La stessa identica struttura è mantenuta su **Dropbox Business** (con *Dropbox Rewind 180 giorni*), su **Chiavetta USB/SSD scollegata in cassaforte** e (quando pronto) sul **NAS aziendale**:

```text
_ARCHIVIO_SVILUPPO_PROGETTO\
├── 00_KIT_EMERGENZA_PC\              ← Script 01, 02, 03 + questo Manuale
├── 01_SOFTWARE_TERZE_PARTI_OFFLINE\  ← Installer congelati (Python 3.14, Git, Node LTS, Inno Setup, VS Code, VC++ x64) + .vsix
├── 02_LIBRERIE_PYTHON_WHEELHOUSE\    ← Pacchetti .whl esatti (app + dev) per ricreare .venv senza Internet
├── 03_CODICE_SORGENTE_BUNDLE\
│   ├── CORRENTE\                     ← Ultimo .bundle Git verificato (aggiornato ogni sera da chiudi_sessione.bat)
│   └── STORICO_RELEASE\              ← .bundle congelati mai sovrascritti per ogni rilascio (v0.1.1, v0.2.0, ...)
├── 04_RELEASE_COMPILATE\             ← Setup_ArchivioDocumentiPro_vX.Y.Z.exe + SHA256SUMS.txt
├── 05_DATI_SYNC_SNAPSHOT\            ← Fotografie dati Sync + PDF reali di collaudo (C:\Collaudo_Archivio_Kit\reali)
└── 06_CASSAFORTE_SEGRETI_CIFRATA\    ← SOLO file cifrati AES-256 (.kdbx KeePassXC / .7z cifrato) — MAI segreti in chiaro!
```

> **Doppia tutela cloud opzionale (2° specchio Git):** per non dipendere dal solo GitHub, puoi aggiungere un repository privato su **GitLab** come remote `backup` (`git remote add backup <url-gitlab>`). Da quel momento `dev/backup_cassaforte.py --serale` aggiorna automaticamente entrambi!

---

## 2. Ricostruzione di un PC Windows Vergine (Passo dopo Passo)

### Passo 1 — Installa gli 8 software base (`01_installa_software.ps1`)
1. Copia la cartella `00_KIT_EMERGENZA_PC` (o tutta `_ARCHIVIO_SVILUPPO_PROGETTO`) dalla USB/Dropbox sul PC nuovo.
2. Apri **PowerShell** e lancia:
   ```powershell
   powershell -ExecutionPolicy Bypass -File ".\00_KIT_EMERGENZA_PC\01_installa_software.ps1"
   ```
   *(Se sei senza Internet, aggiungi `-OfflineOnly` per usare gli installer congelati in `01_SOFTWARE_TERZE_PARTI_OFFLINE\`.)*
3. Lo script installa/verifica automaticamente tutti gli **8 componenti della postazione completa**:
   - **RoboForm** *(Password Manager — Login #0)*
   - **Dropbox** *(Sync Business + Cassaforte)*
   - **Microsoft VC++ Redistributable 2015–2022 x64** *(prerequisito librerie native Windows)*
   - **Python 3.14** *(64-bit, nel PATH)*
   - **Git per Windows** *(nel PATH + profilo globale)*
   - **Node.js LTS** *(per Chrome DevTools QA + controllo sintassi JS)*
   - **Google Chrome** *(browser consigliato + QA automatico)*
   - **Inno Setup 6** *(compilatore installer `.exe`)*
   - **Visual Studio Code** + le **3 estensioni essenziali** (`ms-python.python`, `charliermarsh.ruff`, `bierner.markdown-mermaid`, anche offline da `.vsix` se presenti).
4. Scarica **Google Antigravity** (`https://antigravity.google/`) e **riavvia il PC** (o riapri i terminali) per applicare il `PATH`.

---

### Passo 2 — Login in Ordine Esatto (zero segreti scritti qui)

| Ordine | Servizio | A cosa serve |
| :---: | :--- | :--- |
| **#0** | **RoboForm** (+ eventuale **KeePassXC** offline) | Sblocca password, API Key, codici recupero 2FA e future chiavi `Ed25519` / Code Signing |
| **#1** | **Dropbox Business** | Sincronizza cartella Sync aziendale e `_ARCHIVIO_SVILUPPO_PROGETTO` |
| **#2** | **Account Google** | Accesso Antigravity + Google AI Studio (recupero/revoca API Key) |
| **#3** | **GitHub** (`francescofrosini-wq`) | Download codice (se bloccato/offline, salta pure e usa il Passo 3 in modalità `[2] OFFLINE`!) |

---

### Passo 3 — Ricostruisci `C:\Sviluppo` (Online da GitHub **oppure** 100% Offline da `.bundle`)
1. Fai doppio clic su **`02_ricostruisci_progetti.bat`**.
2. Scegli:
   - **`[1] Online da GitHub`** *(se GitHub non risponde, passa automaticamente al piano B `.bundle`!)*
   - **`[2] 100% OFFLINE da Cassaforte`** *(usa i `.bundle` verificati + i `.whl` della Wheelhouse senza toccare Internet né PyPI!)*
3. Lo script ricostruisce sia **`C:\Sviluppo\Archivio_Documenti`** sia **`C:\Sviluppo\Archivio_BackOffice`**, crea `.venv` esatto da `requirements.lock.txt` + `dev/requirements-dev.lock.txt`, rigenera `C:\Collaudo_Archivio_Kit\sintetici`, esegue test automatici, `Ruff`, controllo JS e `verifica_moduli.py`.

---

### Passo 4 — Checklist Rapida Antigravity & Chrome QA
- [ ] Apri `C:\Sviluppo\Archivio_Documenti` in Google Antigravity *(carica automaticamente `GEMINI.md`)*.
- [ ] Nel Marketplace di Antigravity verifica/installa il plugin **`Chrome DevTools`**.
- [ ] In Google Chrome apri `chrome://inspect/#remote-debugging` e attiva la casella di consenso per i test live.
- [ ] Apri il Cruscotto Unificato con doppio clic su **`C:\Sviluppo\Archivio_BackOffice\apri_cruscotto.bat`**.

---

### Passo 5 — Ripristina Dati Aziendali nell'App & Verifiche Sicurezza
1. Avvia **`C:\Sviluppo\Archivio_Documenti\avvia.bat`** → **Impostazioni & Sync** → inserisci API Key + cartella Sync Dropbox → **Importa da Sync**.
2. Verifica una volta l'anno: repo GitHub/GitLab **Private**, **2FA** attiva + codici di recupero in cassaforte cifrata + copia cartacea, **BitLocker** attivo su entrambi i PC, **Dropbox Rewind 180 giorni** attivo, e 1 test di ripristino offline in Windows Sandbox.

---

## 3. Inventario Progetti in `C:\Sviluppo`

| # | Cartella locale | Scopo & Visibilità | Branch attivo | Uso |
| :-: | :--- | :--- | :---: | :--- |
| **1** | `C:\Sviluppo\Archivio_Documenti` | **Prodotto & Tecnica** *(condivisibile in futuro con revisori codice `COM-21`)* | `sviluppo-v0` *(stabile: `main`)* | App reale `:8765`, DEV `:8766`, Installer `.exe` |
| **2** | `C:\Sviluppo\Archivio_BackOffice` | **Cabina di Regia Aziendale** *(privatissimo 100% solo tuo)* | `main` | Cruscotto Unificato, Margini/Break-Even, futuro Clienti/Licenze/Pagamenti/AI |
