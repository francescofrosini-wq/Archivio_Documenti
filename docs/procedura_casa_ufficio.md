# Procedura Completa: Ambiente di Sviluppo e Continuità Casa ↔ Ufficio

> **⚡ Comandi e Gate Esatti (vedi Tabella comandi unica in `docs/governance/GLOBAL_GEMINI.md` — solo MAIUSCOLO da solo su una riga, mai minuscole/abbreviazioni/sinonimi o "sì"/"ok"):**
> - **`AUTORIZZO`** *(o `AUTORIZZO <elenco file/ID>`)* → modifica/scrittura file (inclusa home utente `~/.gemini/*`).
> - **`SALTA QUOTE <azione>`** → salta il controllo quote per quel singolo ID/azione (riservato all'utente; non supera `🔴 ROSSO`).
> - **`ACCETTO AUDIT RIDOTTO <lotto>`** → consente 1 singolo pre-controllo `COM-21` sotto il modello minimo.
> - **`APRI SESSIONE`** / **`CHIUDI SESSIONE`** → avvia/riprende o prepara la chiusura della sessione di lavoro. **`SEGUE`** / **`FINE`** / **`STOP`** / **`RUOLO REVISORE`** completano la tabella comandi.

Questa guida spiega passo dopo passo (senza dare nulla per scontato) come:
1. **Tenere separati Codice, Dati Aziendali Reali e Dati di Prova (`DEV`)** senza mai far entrare file di sviluppo nel software rilasciato ai clienti;
2. **Allestire un PC nuovo o allineare Casa e Ufficio** in un clic con la cartella `dev/`;
3. **Riprendere esattamente la stessa sessione di lavoro tra Casa e Ufficio** con Antigravity e GitHub;
4. **Tenere sincronizzati i dati aziendali** tra i 2 PC su reti diverse.

---

## Regola d'Oro — I "3 Ambienti PC" Separati (da non confondere con i "4 Cassetti" documentali in `docs/`)

> **Mai tenere il codice sorgente Git dentro OneDrive, Dropbox o Google Drive!**
> Git e i servizi cloud litigano sui file interni di `.git` e possono creare conflitti quando lavori da 2 PC.

| Ambiente PC | Percorso standard su entrambi i PC | Come si sincronizza | Cosa contiene |
| :--- | :--- | :--- | :--- |
| **1. Codice & Officina** | **`C:\Sviluppo\Archivio_Documenti`** *(fuori da Dropbox/OneDrive!)* | **Solo GitHub** (`git pull` / `git push`) | Codice, test, `GEMINI.md`, `CODA_LAVORI.md`, specifiche, `requirements.lock.txt`, script `dev/` |
| **2. Dati Aziendali Reali** | `%LOCALAPPDATA%\ArchivioDocumentiPro` | **Cartella Sync su Dropbox Business** (Sync cifrato E2E Zero-Knowledge o *Esporta / Importa* legacy) | Database SQLite reale, PDF archiviati, backup, chiavi DPAPI (solo locali) |
| **3. Ambiente di Prova (`DEV`)** | `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV` | **Nessuno** *(salvo cartella `DEV` dedicata in collaudo Sync cifrato su porta `8766`)* | Database separato per testare nuove funzioni senza rischiare i dati veri |

> **Ripristino completo da PC vergine (Disaster Recovery):**
> Per la procedura completa con installazione automatica software (`winget` — RoboForm, Dropbox, Python 3.14, Git, Chrome), ordine esatto dei login e backup offline 3-2-1 su chiavetta USB / NAS, usa il **`Kit_Emergenza_PC`** in **`dev/kit_emergenza_pc/00_MANUALE_RIPRISTINO_EMERGENZA.md`** (da tenere sempre copiato anche su **Dropbox Business** e **chiavetta USB** tramite `dev\kit_emergenza_pc\03_backup_emergenza.bat`).

### Separazione rigorosa: Prodotto vs Officina di Sviluppo
Il generatore dell'installer (`installer/build_installer.ps1`) usa una **lista bianca chiusa**: nel software distribuito all'utente finale entrano **solo** `backend/`, `frontend/`, `avvia.bat`, `requirements.txt`, `CHANGELOG.md` e `docs/guida_ufficio.md`.
Tutta l'officina di progettazione (`dev/`, `tests/`, `GEMINI.md`, `CODA_LAVORI.md`, `CRUSCOTTO_GLOBALE.md`, `docs/governance/`, `docs/business/`, `docs/ricerche/`, `docs/collaudi/`, `docs/roadmap.md`, `docs/specifiche/specifica_*.md`, `docs/procedura_casa_ufficio.md`, `ruff.toml`, `.venv/`, `.git/`) **non entra mai** nel pacchetto rilasciato.

---

## Parte 1 — Prima Installazione su un PC Nuovo (da fare una volta sola)

### 1.1 Installare i programmi base (automatico in 1 clic con `Kit_Emergenza_PC`)
Su un PC Windows vergine, apri la copia di `Kit_Emergenza_PC` (da Dropbox Business o dalla chiavetta USB di emergenza) e segui **`00_MANUALE_RIPRISTINO_EMERGENZA.md`**:
- **`01_installa_software.ps1`** installa via `winget`: **RoboForm** (Login #0), **Dropbox**, **Python 3.14**, **Git per Windows** (aggiungendolo al `PATH`), **Google Chrome** e apre la pagina ufficiale di **Google Antigravity**.
- **`02_ricostruisci_progetti.bat`** crea `C:\Sviluppo`, clona `Archivio_Documenti` sul branch attivo (es. `feat/sync-cifrato` o `main`) e lancia automaticamente `dev\prepara_postazione.bat` (con librerie congelate da `requirements.lock.txt`).

*(In alternativa, se installi a mano: Python 3.14 con **`[✓] Add python.exe to PATH`**, Git con **`Git from the command line and also from 3rd-party software`**, Dropbox Business, RoboForm e Google Antigravity.)*

### 1.2 Scaricare il progetto fuori da OneDrive
Apri **PowerShell** e lancia (sostituendo `<branch-attivo>` con il branch in `STATO_CORRENTE.md`, es. `feat/sync-cifrato` o `main`):
```powershell
New-Item -ItemType Directory -Path "C:\Sviluppo" -Force | Out-Null
git clone -b <branch-attivo> https://github.com/<account>/Archivio_Documenti.git "C:\Sviluppo\Archivio_Documenti"
cd "C:\Sviluppo\Archivio_Documenti"
git fetch --all --tags
git config --global user.name "<Nome>"
git config --global user.email "<email-git>"
```

### 1.3 Preparare l'ambiente con 1 clic (`dev\prepara_postazione.bat`)
Fai doppio clic su **`C:\Sviluppo\Archivio_Documenti\dev\prepara_postazione.bat`**.
Lo script fa tutto in automatico:
- verifica Git, Python e che la cartella sia fuori da OneDrive;
- crea l'ambiente virtuale isolato **`.venv`** (non sporca Windows);
- installa le versioni esatte congelate da `requirements.lock.txt` + `dev\requirements-dev.lock.txt` (`pytest`, `ruff`, `pip-licenses`, `pip-audit`) **senza** fallback silenzioso ai file `>=`;
- verifica ambiente/governance (`check_ambiente.py --verifica`) e segreti (`--controllo-segreti`), bloccando su errore (`exit 15` / `30`);
- esegue **tutti i test automatici (`pytest`)**, **Ruff**, **controllo JS**, **`verifica_moduli.py`** (`--with-audit` con `pip-audit` online) e la **verifica licenze commerciali token-level** (zero GPL/AGPL, anche in doppie licenze).

Se alla fine vedi **`[OK] POSTAZIONE PRONTA AL 100%!`**, apri `C:\Sviluppo\Archivio_Documenti` in Antigravity!

### 1.4 Configurazione iniziale dell'app (una volta sola per ciascun PC)
1. Avvia l'app reale con doppio clic su **`avvia.bat`** (`http://127.0.0.1:8765/documenti`).
2. Vai in **⚙️ Impostazioni & Sync**:
   - Inserisci la tua **API Key Gemini** (da **RoboForm** o Google AI Studio) e premi **Salva API Key** *(cifrata localmente DPAPI su quel PC)*.
   - Imposta il percorso della **Cartella Sync condivisa** su **Dropbox Business** (es. `Dropbox\ArchivioDocumenti_Sync`) e premi **Salva percorso**.
   - Se dall'altro PC hai già esportato dati, premi **⬇️ Importa da Sync**.

---

## Parte 2 — `[ARCHIVIATA]` Migrazione Una-Tantum del PC di Casa (storico)

Migrazione completata: entrambi i PC lavorano già fuori da OneDrive in `C:\Sviluppo\Archivio_Documenti`. Per una nuova installazione o ripristino usa esclusivamente la **Parte 1** (con il branch attivo indicato in `STATO_CORRENTE.md`).

---

## Parte 3 — Routine Giornaliera: Casa ↔ Ufficio (con gli script 1-clic)

### Quando ARRIVI sul PC (Casa o Ufficio)
1. Fai doppio clic su **`dev\inizia_sessione.bat`**: scarica le ultime novità da GitHub (`git fetch --all --tags` + `git pull`), verifica software e `GLOBAL_GEMINI.md` (`check_ambiente.py --verifica`: si blocca con exit `15` se diverso, mancante, più recente in locale o illeggibile!), allinea `.venv` dai lockfile app/dev e lancia i test rapidi (`pytest`).
   - Se `check_ambiente.py --verifica` segnala governance da riallineare (non anti-downgrade), segui sempre: **verifica anti-downgrade → backup `.bak` di `%USERPROFILE%\.gemini\GEMINI.md` → `AUTORIZZO` → copia → nuovo `--verifica` (`exit 0`)**.
2. **Dati aziendali:** se avevi esportato dati dall'altro PC, avvia l'app (`avvia.bat`) e aggiorna dal Sync (cifrato Zero-Knowledge o *Esporta / Importa* legacy).
3. **Riprendi la sessione in Antigravity** aprendo la cartella del progetto e scrivendo solo:
   > **`APRI SESSIONE`** *(legge `STATO_CORRENTE.md` + riquadro **`🔁 Passaggio PC`**, rileva `$env:COMPUTERNAME`, confronta con `git`/test reali e chiede lo stato quote salvo **`SALTA QUOTE <azione>`**).*

### Quando vuoi fare PROVE senza rischiare i dati reali
- Fai doppio clic su **`dev\avvia_dev.bat`**: apre un'istanza separata su **`http://127.0.0.1:8766/documenti`** con un database tutto suo (`%LOCALAPPDATA%\ArchivioDocumentiPro_DEV`). I dati reali su porta `8765` restano intoccati!

### Quando FINISCI di lavorare sul PC
1. **Dati reali (se modificati):** nell'app su porta `8765` vai in **⚙️ Impostazioni & Sync → Invia aggiornamenti / Esporta verso Sync** e attendi la fine del caricamento cloud.
2. **Codice & Appunti:** fai doppio clic su **`dev\chiudi_sessione.bat`** per verificare segreti (exit `30` blocca backup/snapshot!), `GLOBAL_GEMINI.md` (`--verifica`), `pytest`, Ruff, JS, `verifica_moduli.py` e stato Git; poi scrivi **`CHIUDI SESSIONE`** ad Antigravity per aggiornare `STATO_CORRENTE.md` (`Passaggio PC`, includendo eventuali azioni fuori Git o file nuovi untracked/governance), valutare eventuali ricerche notturne con controllo quote e fare commit/push dopo **`AUTORIZZO`**.

---

## Parte 4 — Struttura dei Branch su GitHub

- **`main`** *(Branch predefinito su GitHub)*: contiene sempre e solo l'ultima **versione stabile rilasciata** (es. `v0.1.0`, poi `v0.1.1`, `v0.2.0`...).
- **Branch dedicati** (es. `feat/sync-cifrato`, `fix/v0.1.4`, `feat/v0.2.0`): un branch separato per ogni blocco o patch condiviso tra Casa e Ufficio (ex `sviluppo-v0`).
- **Tag Git** (`v0.0.0-archivio-v3.1.6`, `v0.1.0`, ...): fotografie storiche congelate e permanenti di ogni versione.

**Come verificare/impostare `main` come branch predefinito su GitHub (una volta sola dal browser):**
1. Apri le impostazioni branch del repository GitHub (`.../settings/branches`).
2. Alla voce **Default branch**, clicca le due freccette di cambio branch (`⇄`).
3. Seleziona **`main`** e conferma con **Update**.

---

## Parte 5 — Risoluzione Rapida degli Imprevisti Più Comuni

1. **`git` o `python` non riconosciuti subito dopo l'installazione:**
   - Chiudi completamente PowerShell e Antigravity e riaprili: Windows carica il nuovo `PATH` solo nelle finestre aperte dopo l'installazione.
2. **Git chiede login o dà errore autenticazione su GitHub:**
   - Lancia `git pull` da una normale finestra PowerShell: si aprirà **GitHub Credential Manager** per autenticarti col browser.
3. **Ho modificato un file su PC 2 dimenticandomi di lanciare `dev\inizia_sessione.bat` prima:**
   - Nessun panico! Chiedi ad Antigravity: *"Controlla `git status` e allineami con `origin/<branch-attivo>` senza perdere le mie modifiche"*.
