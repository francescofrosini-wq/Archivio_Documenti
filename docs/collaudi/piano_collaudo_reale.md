# Piano di Collaudo Reale Ripetibile — Archivio Documenti Pro

> **Scopo:** elenco vivo, ripetibile e modulare di verifiche sul software reale (interfaccia browser, installer Windows, antivirus, scansioni reali, Gemini Flash/Pro, Sync 2 PC e futura blindatura commerciale) da rieseguire a ogni nuova release (`v0.1.1`, `v0.2.0`, `v0.3.0`, ..., `v1.0.0`).
> **Regola di crescita:** ogni volta che nasce un nuovo modulo o una nuova versione, si aggiungono qui i nuovi casi `TC-XX` senza mai rimuovere i test dei moduli esistenti (protezione anti-regressione).
> *(Documento di officina: non entra mai nell'installer distribuito ai clienti.)*

---

## 1. Come si usa (Legenda, Due Velocità e Ambiente Sicuro)

### Chi esegue ciascun test
- **🤖 `[AGENT-DEV]`** — Eseguibile da Antigravity sull'app reale di prova (`dev\avvia_dev.bat`, porta **`8766`**, database isolato `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV`) aprendo Chrome, caricando i file sintetici e verificando l'interfaccia reale.
- **👤 `[UTENTE]`** — Eseguito manualmente su PC reale (installer `.exe` con antivirus attivo, Windows Sandbox, 2–3 documenti aziendali veri con Gemini reale, Sync reale Casa ↔ Ufficio su Dropbox, controllo leggibilità su monitor).
- **🤝 `[MISTO]`** — Antigravity esegue la parte tecnica/ripetitiva e l'utente verifica l'esito finale contabile/visivo.

### Due velocità di collaudo
- **⚡ Giro Rapido (`★` — 10–15 min):** solo i test contrassegnati con `★`, obbligatorio per piccole patch e verifiche veloci.
- **🔎 Giro Completo di Release (30–60 min):** tutti i test attivi per la versione corrente, obbligatorio prima di ogni tag/rilascio ufficiale.

### Ambiente di prova sicuro
- **Mai sporcare i dati aziendali reali (`porta 8765`, `%LOCALAPPDATA%\ArchivioDocumentiPro`)** per i test distruttivi/sintetici!
- Per tutte le prove ripetitive usare sempre **`dev\avvia_dev.bat`** (`http://127.0.0.1:8766/documenti`, dati isolati in `%LOCALAPPDATA%\ArchivioDocumentiPro_DEV`).
- Per testare installazioni "a freddo" su Windows vergine usare **Windows Sandbox** (inclusa in Windows 10/11 Pro su entrambi i PC Casa e Ufficio) oppure un **2° account Windows Standard** (senza diritti di amministratore, es. `Test Utente è`).

---

## 2. Paletti, Requisiti Minimi e Mappa Piattaforme Target

### Requisiti minimi di installazione (da verificare automaticamente nell'installer)

| Requisito | Minimo obbligatorio (blocco se inferiore) | Consigliato | Note |
| :--- | :--- | :--- | :--- |
| **Sistema Operativo** | **Windows 10 (64-bit, v. 1903+)** o **Windows 11 (64-bit)** | Windows 11 64-bit | Blocco esplicito su Windows 7/8/8.1 e sistemi 32-bit (fuori supporto sicurezza / CRA) |
| **Architettura CPU** | **64-bit (`x64`)** | Multi-core moderno | Enforced nativamente in Inno Setup (`x64compatible`) |
| **Memoria RAM** | **4 GB** | **8 GB+** | Necessaria per precontrollo scansioni ad alta risoluzione (`Pillow`) |
| **Spazio su disco** | **500 MB liberi** (app) | **2 GB+ liberi** (archivio PDF e backup) | Previene errori SQLite da disco pieno |
| **Browser** | Chrome, Edge o Firefox aggiornato | Chrome o Edge | Edge è già preinstallato su tutti i Windows 10/11 |
| **Connessione Internet** | **Non richiesta** per installare *(con pacchetto offline)* né per consultazione/XML | Solo per Gemini AI e Sync cloud | L'archivio resta sempre consultabile offline |

*(Prerequisito temporaneo solo per sviluppo interno `v0.1.x`–`v0.2.x`: Python 3.12+ presente sul PC. Eliminato definitivamente col pacchetto 100% offline / compilazione binaria Nuitka.)*

### Mappa piattaforme target
- **Fascia A — Attive ORA (`v0.1.x` → `v0.5.0`):** Windows 10/11 64-bit, Utente Admin e Utente Standard senza privilegi, nomi utente con spazi/accenti, Chrome/Edge/Firefox, Dropbox/OneDrive/Google Drive, Windows Defender/Kaspersky/Avast/Bitdefender.
- **Fascia B — Pre-vendita & Future (`v1.0.0+`):** Windows vergine **senza Python e senza Internet** (pacchetto offline / Nuitka + firma digitale *Code Signing*), **macOS** (`.dmg` firmato/notarizzato + Keychain, `COM-10`), **Rete LAN multi-utente** (`LAN_SERVER` / PostgreSQL), **PWA Smartphone** (`MOD-02`).

---

## 3. Checklist Operativa di Collaudo (`TC-01` → `TC-55`)

### Blocco 1 — Installazione, Aggiornamento, Piattaforme & Avvio

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-01`** | `v0.1.1` | 🤖 | `★` | Compilare l'installer eseguendo `installer\build_installer.ps1` e verificare i file inclusi nello stage | Codice pulito + Inno Setup 6 | Crea `dist\Setup_ArchivioDocumentiPro_vX.Y.Z.exe` con la versione di `backend/version.py`; **zero** file di officina (`dev/`, `tests/`, `.git/`, `GEMINI.md`, `CODA_LAVORI.md`) |
| **`TC-02`** | `v0.1.1` | 👤 | `★` | Lanciare `Setup_ArchivioDocumentiPro_vX.Y.Z.exe` con **antivirus attivo** (Kaspersky / Windows Defender) | `.exe` compilato | Nessun blocco o quarantena antivirus; wizard in italiano; configurazione `.venv` senza errori; `avvia.bat` apre regolarmente il browser |
| **`TC-03`** | `v0.1.1` | 👤 | `★` | Rilanciare l'installer sopra un'installazione già esistente e aprire l'app dal collegamento Desktop | Almeno 1 doc + API Key salvata | Tutti i dati in `%LOCALAPPDATA%\ArchivioDocumentiPro` (DB, PDF, regole, template, Sync, API Key DPAPI) restano **intatti al 100%** e la versione in UI è aggiornata |
| **`TC-04`** | `v0.1.1` | 🤖 | `★` | Avviare l'ambiente isolato `dev\avvia_dev.bat` (`127.0.0.1:8766`) | `.venv` pronta | Server risponde su `8766`, `/documenti` si apre con zero errori in console browser, versione = `version.py`, dati reali su `8765` intoccati |
| **`TC-05a`** | `v0.1.1` | 👤 | Completo | Installare e avviare da un **Account Windows Standard (no Admin)** con **spazi e accenti** nel nome utente (es. `Test Utente è`) | 2° utente Windows | Installazione in `%LOCALAPPDATA%`, creazione `.venv`, avvio browser e salvataggio DPAPI funzionano senza chiedere password Admin né errori di percorso |
| **`TC-05b`** | `v0.1.1` | 👤 | Completo | **Doppio avvio involontario:** cliccare due volte sul collegamento Desktop mentre l'app è già attiva su `8765` | App già avviata | Comportamento pulito e comprensibile (nessun crash silenzioso né corruzione del database SQLite WAL) |
| **`TC-05c`** | `v0.1.1` | 👤 | Completo | **Avvio Offline:** disconnettere Wi-Fi/rete e aprire l'app | Rete disconnessa | L'app si apre regolarmente, permette ricerca, consultazione PDF e revisione; segnala errore chiaro **solo** tentando di inviare a Gemini |
| **`TC-05d`** | `v0.1.1` | 👤 | Completo | Aprire `http://127.0.0.1:8765/documenti` su **Microsoft Edge** (oltre a Chrome) | Edge installato | Layout, tabelle, PDF affiancato, bottoni `📋 Copia` e `BroadcastChannel` funzionano identici a Chrome |
| **`TC-05e`** | `v0.1.1` → `v1.0.0` | 👤 | Completo | **Windows Sandbox vergine (Windows Pro):** trascinare l'installer dentro Windows Sandbox senza Python e (da `v1.0.0`) con rete disattivata | Windows Pro Sandbox | Oggi (`v0.1.x`): messaggio chiaro che invita a installare Python; da pacchetto offline/`v1.0.0`: installazione e avvio completi **senza Python e senza Internet** + blocco pulito se requisiti minimi non rispettati |
| **`TC-06`** | `v0.1.1` | 👤 | Completo | Disinstallare l'app da Windows (in Sandbox o PC di prova) | App installata | Rimuove `%LOCALAPPDATA%\ArchivioDocumentiPro_App` e collegamenti, ma lascia **intatti** i dati aziendali in `%LOCALAPPDATA%\ArchivioDocumentiPro` |
| **`TC-07`** | `v1.0.0` | 🤝 | `★` *(v1.0)* | **Contratto EULA obbligatorio & Telemetria pulita `install/upgrade/uninstall`:** provare installazione, aggiornamento e disinstallazione (online con consenso, online senza consenso e offline) | Installer `v1.0.0` | Impossibile installare senza accettare il contratto; con consenso online invia solo evento tecnico anonimo (zero scansioni WMI/antivirus/programmi); senza consenso o offline zero invii e zero blocchi; scrive `install_history.log` locale |

---

### Blocco 2 — Ingresso & Precontrollo Locale (Livello 1 — Costo AI = 0 €)

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-08`** | `v0.1.0` | 🤖 | `★` | Trascinare insieme in `📥 Ingresso & Coda` file rotto, file 0 byte, file protetto da password e 1 PDF valido | `01_corrotto.pdf`, `02_vuoto.pdf`, `03_protetto_password.pdf` + 1 valido | I 3 file difettosi vengono bloccati in locale con motivo chiaro (**0 chiamate Gemini**); il file valido prosegue normalmente senza bloccare il lotto |
| **`TC-09`** | `v0.1.0` | 🤖 | `★` | Caricare 2 copie dello stesso PDF nello stesso lotto, poi ricaricarlo di nuovo in un secondo lotto | Qualsiasi PDF valido del Kit | La copia viene intercettata da SHA-256 e saltata a costo `0 €` sia intra-lotto sia contro l'archivio esistente |
| **`TC-10`** | `v0.1.1` | 🤖 | `★` | Caricare un volantino PDF non pertinente; provare **`▶ Forza invio a Gemini`**; poi creare una regola `SCARTA_IN_LOCALE` in `/regole` e caricare un PDF contenente la parola bloccata | `04_volantino_non_pertinente.pdf`, `05_regola_scarta_locale.pdf` | Il volantino finisce in `SCARTATO_LOCALE` (forzabile con 1 clic); il PDF con regola `SCARTA_IN_LOCALE` viene scartato subito in locale |
| **`TC-11`** | `v0.1.1` | 🤖 | `★` | Caricare una scansione pura (solo immagine, zero testo) avente `/CreationDate` scanner recente | `06_scansione_pura_con_creationdate.pdf` | Classificata **`SCANSIONE`**, **NON** scartata dal filtro pertinenza, ignora `/CreationDate` e mostra in coda la fonte reale della data |
| **`TC-12`** | `v0.1.1` | 🤖 | `★` | Caricare un plico scansionato con 1 pag. buona, 1 retro bianco, 1 pag. scura/bassa ris. (`<700 px`) e 1 pag. ruotata | `07_scansione_mista_qualita.pdf` | Con `[✓] Scarta fogli bianchi` attivo il retro bianco viene escluso in automatico; la pagina scarsa mostra i bottoni **`🗑️ Scarta dal plico`** e **`▶ Invia comunque`**; la pagina ruotata segnala l'avviso orientamento |
| **`TC-13`** | `v0.1.0` | 🤖 | Completo | Caricare in ordine sparso 3 PDF nativi datati Marzo, Gennaio e Febbraio | `08_lotto_3_date/` | La coda li ordina automaticamente dal più vecchio al più recente (Gennaio → Febbraio → Marzo) |
| **`TC-14`** | `v0.1.1` | 🤖 | Completo | Verificare proposta `📄 Documento singolo` su PDF nativo multipagina e `📚 Plico scansionato` + divisione automatica su plico grande (30 pagine) | `09_plico_grande_30_pagine.pdf` | Sul 30 pagine compare avviso blocco grande (numero pagine + tempo stimato) e divisione locale ordinata (`parte 1/2: pag. 1-25`, `parte 2/2: pag. 26-30`) |
| **`TC-15`** | `v0.1.0` | 🤖 | Completo | Ricaricare/chiudere e riaprire la scheda del browser mentre la coda contiene lavori | Coda con almeno 1 voce | Lo stato della coda SQLite rimane persistente senza perdite |
| **`TC-16`** | `v0.1.1` | 👤 | `★` | Caricare 1 plico cartaceo reale uscito dallo scanner dell'ufficio (fronte/retro con almeno 1 pagina bianca) | **`R01_plico_scanner_reale.pdf`** | Riconosciuto come `SCANSIONE`, fogli bianchi individuati correttamente, conteggio pagine utili esatto |

---

### Blocco 3 — Lettura Gemini, Template & Valute (Livello 2)

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-17`** | `v0.1.0` | 🤝 | `★` | Inviare a Gemini Flash reale 1 DDT/Fattura PDF nativo e 1 DDT scansionato cartaceo vero in ambiente `DEV` | **`R02_ddt_nativo.pdf`**, **`R03_ddt_scansionato_reale.pdf`** | Connessione riuscita senza errori di modello; estratti correttamente fornitore, tipo, numero, data, righe e totali |
| **`TC-18`** | `v0.1.1` | 🤖 | `★` | In `/fornitori` creare 2 template per lo stesso fornitore (es. `DDT` + `FATTURA` o variante `V2_2026`), cercare, modificare, disattivare `⏸`, riattivare `▶` ed eliminare | Ambiente `DEV` | Tutte le operazioni funzionano senza errori; nessun limite a 12; ricerca istantanea su fornitore/tipo/variante/area |
| **`TC-19`** | `v0.1.1` | 🤝 | `★` | Aprire un documento senza template → cliccare **`🧩 Proponi Template`** → verificare/correggere la scheda leggibile → **`💾 Approva e salva`** → **`🔄 Rielabora con Flash`** | **`R02`** o **`R03`** senza template | Si apre la scheda leggibile (zero JSON grezzo); il template appare in `/fornitori`; la rielaborazione lo usa incrementando il contatore `usi` |
| **`TC-20`** | `v0.1.1` | 🤝 | Completo | Elaborare un documento con un template volutamente errato fino a ottenere `SQUADRATURA`/`DA_REVISIONARE` → premere **`🔄 Riprova lettura libera (senza template)`**; ripetere 2–3 fallimenti consecutivi | Template errato in `DEV` | Compare l'avviso cambio layout + bottone `Lettura libera`; dopo 2–3 fallimenti consecutivi in `/fornitori` appare il badge **`⚠️ Layout forse cambiato`** |
| **`TC-21`** | `v0.1.1` | 👤 | Completo | Caricare in `DEV` i 35 template finti + 1 template reale fuori dalla top 10, poi inviare la scansione di quel fornitore | `13_set_35_template_finti.json` + **`R03`** | Gestisce senza rallentamenti 35+ template; se al 1° giro la scansione non è OK, scatta in automatico il **2° giro mirato Flash** coi template del fornitore |
| **`TC-22`** | `v0.1.1` | 👤 | Completo | Provare **`⚡ Rielabora PRO`** manualmente su un documento complesso; verificare in Impostazioni la spunta *PRO automatico su SQUADRATURA* (sia spenta sia accesa) | Quota API PRO attiva | Il bottone manuale elabora con PRO; l'interruttore automatico rispetta esattamente stato spento/acceso |
| **`TC-23`** | `v0.1.1` | 🤝 | `★` | Verificare 1 DDT italiano (`EUR`), 1 fattura estera (`UE` / `EXTRA_UE` in `USD`/`GBP`/`CHF`) e 1 scansione con nota a matita a margine | **`R03`** (con matita) + **`R04_fattura_estera.pdf`** | Su `EUR` i campi `tasso_cambio`/`controvalore_eur` sono **nascosti**; sulla fattura estera compaiono `valuta`, `area_fiscale`, `tasso_cambio`, `controvalore_eur`; la scritta a matita popola `nota_a_mano` |
| **`TC-24`** | `v0.1.1` | 👤 | `★` | **Casi speciali reali fornitori:** caricare 1 **DDT cieco** (senza prezzi) e 1 **DDT multipagina** (sia nello stesso plico sia su 2 blocchi distinti) | **`R06a_ddt_cieco.pdf`**, **`R06b_ddt_multipagina.pdf`** | Il DDT cieco non genera falsi allarmi di squadratura; il DDT multipagina viene accorpato correttamente solo a parità di Fornitore+Tipo+Numero (in caso di dubbio va in `DA_REVISIONARE` senza fusioni forzate) |

---

### Blocco 4 — Guardie Contabili Inviolabili & Motore Regole (Livello 3)

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-25`** | `v0.1.0` / `v0.1.1` | 🤝 | `★` | **Regola 1 (Moltiplicatori & Sconti):** elaborare 1 DDT reale con prezzo `/1000` (o `/100`), sconto reale in cascata (es. `50+10`) e colonna IVA | **`R05_ddt_cavi_molt1000_bobina.pdf`** | Divisore in `moltiplicatore` (`0.001` / `0.01`, anche se Gemini aveva lasciato `1.0`); eventuali sconti fantasma/IVA azzerati a `'0'`; sconti reali in cascata esatti |
| **`TC-26`** | `v0.1.0` | 🤝 | `★` | **Regola 2 (Codice Bobina vs Collo):** elaborare 1 DDT con codice bobina numerico (e/o codice collo tipo `AB12345`) | **`R05_ddt_cavi_molt1000_bobina.pdf`** | Solo il codice bobina numerico resta univoco sulla riga articolo; eventuali codici imballo/collo (2 lettere + numeri) vengono scartati |
| **`TC-27`** | `v0.1.0` | 🤖 | `★` | **Regola 3 (Tolleranza `0,05 €` & precedenza `imponibile`):** nel dettaglio forzare uno scarto di `0,03 €` (salva) e poi di `0,15 €` (salva) su un documento con sia `imponibile` sia `totale_dichiarato` | Documento in `DEV` | Con scarto `≤ 0,05 €` stato **`✅ OK`**; con scarto `> 0,05 €` stato **`🔴 SQUADRATURA`**; il confronto usa sempre `imponibile` prima di `totale_dichiarato` |
| **`TC-28`** | `v0.1.0` | 🤖 | `★` | **Regola 4 (Divieto fallback `DDT`):** caricare un documento generico senza chiari riferimenti di trasporto | `10_doc_ambiguo_senza_trasporto.pdf` | **Mai** classificato automaticamente `DDT`: finisce in **`DA_REVISIONARE`** con banner rosso **`⛔`** |
| **`TC-29`** | `v0.1.1` | 🤝 | `★` | **Riquadro blu correzioni + icona `🔧` su `OK`:** aprire un documento dove una guardia ha corretto moltiplicatore/sconto/bobina e il totale quadra | **`R05`** o documento corretto | Stato **`✅ OK`** (nessun falso allarme giallo), icona discreta **`🔧`** in lista `/documenti` e riquadro blu leggibile **`🔧 Correzioni automatiche applicate`** nel dettaglio |
| **`TC-30`** | `v0.1.1` | 🤖 | Completo | **Regole post-Gemini su scansioni + `SET_DIVISORE`:** creare una regola `SET_TIPO_DOCUMENTO` e una `SET_DIVISORE` in `/regole` e applicarle a una scansione | Scansione in `DEV` | Le regole vengono applicate anche dopo Gemini sulle scansioni; `SET_DIVISORE` aggiorna i calcoli reali di riga |
| **`TC-31`** | `v0.1.0` | 🤖 | Completo | **Versioning & Rollback Regole:** modificare una regola 2 volte in `/regole`, aprire la cronologia versioni e ripristinare la versione 1 | Regola di prova in `DEV` | Ripristino pulito dei valori originali senza duplicare la regola |

---

### Blocco 5 — Revisione Rapida, Unione Orfani & Multi-Finestra (Livello 4)

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-32`** | `v0.1.0` | 🤖 | `★` | Aprire un documento `DA_REVISIONARE` o `SQUADRATURA`, modificare un campo e premere **`Ctrl+S`** | Documento da revisionare in `DEV` | PDF si apre automaticamente affiancato alla tabella; banner `#detailMotivo` (`⛔`/`⚠️`) leggibile su tema Chiaro e Scuro; `Ctrl+S` salva senza ricaricare la pagina |
| **`TC-33`** | `v0.1.1` | 🤖 | `★` | Con ≥2 documenti da revisionare, correggere il 1° e cliccare **`✅ Salva e prossimo da revisionare ▶`** (testare anche `◀ Prec.` / `Succ. ▶`) | ≥2 documenti da revisionare | Salva il 1° e passa subito al successivo; finiti tutti i documenti da revisionare propone il ritorno all'elenco |
| **`TC-34`** | `v0.1.1` | 🤖 | `★` | Su un documento con avviso *"Intestatario non corrisponde"*, cliccare **`➕ Aggiungi "..." agli alias della mia azienda`** | Documento con destinatario abbreviato | Alias salvato automaticamente in Impostazioni Azienda; il falso allarme intestatario sparisce |
| **`TC-35`** | `v0.1.1` | 🤖 | `★` | Caricare 2 pagine spezzate, aprire l'orfano → cliccare **`🔗 Unisci`** → scegliere il documento madre | `11_ddt_spezzato_pag1.pdf`, `12_ddt_spezzato_pag2_orfana.pdf` | Righe unite senza duplicati, PDF orfano accodato in fondo al PDF madre, totale ricalcolato e documento orfano eliminato |
| **`TC-36`** | `v0.1.1` | 🤖 | Completo | Confermare un documento come **`✅ OK`**, poi ricaricare una seconda scansione dello stesso fornitore+numero+data (con hash diverso) | Documento `OK` in `DEV` | Smart Merge **NON** mescola né sovrascrive silenziosamente righe nel documento già `OK`, registrando l'evento di protezione |
| **`TC-37`** | `v0.1.0` | 🤖 | `★` | **Multi-Finestra (`↗`) + `BroadcastChannel`:** aprire `/documenti` in Scheda 1 e un documento in Scheda 2 col tasto `↗`; mettere un filtro in Scheda 1; salvare o cambiare tema in Scheda 2 | 2 schede browser aperte | Ogni scheda conserva filtri indipendenti, ma salvataggio documento e cambio tema si aggiornano **in tempo reale** anche su Scheda 1 senza F5 |
| **`TC-38`** | `v0.1.0` | 🤖 | Completo | Provare **`✅ Segna OK`**, **`🗑️ Scarta`** e **`💥 Elimina`** su un documento di prova | Documento di prova in `DEV` | Stati e contatori aggiornati; `Elimina` chiede conferma esplicita prima di rimuovere il record |
| **`TC-39`** | `v0.1.0` | 🤖 | `★` | **Modifica completa righe + PDF nativo:** aggiungere una riga manuale, eliminarne un'altra, salvare e cliccare **`📄 Apri PDF`** | Documento in `DEV` | Totale ricalcolato correttamente ad ogni modifica riga; `📄 Apri PDF` apre il PDF completo in una nuova scheda del browser |

---

### Blocco 6 — Riconciliazione, Bottoni `📋 Copia`, Log & Impostazioni (Livello 5)

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-40`** | `v0.1.0` | 🤖 | `★` | In `/riconciliazione` con ≥1 Fattura abbinata a 1 DDT + ≥1 DDT scoperto, cliccare `🔄 Calcola`, filtrare Anno/Mese e aprire un documento con `↗` | **`R07_fattura_collegata_a_ddt.pdf`** (o coppia in `DEV`) | Contatori esatti (DDT, Fatture, Abbinamenti, Scoperti); i collegamenti aprono la scheda corretta |
| **`TC-41`** | `v0.1.1` | 🤖 | `★` | Testare **tutti e 5 i bottoni `📋 Copia`**: Diagnostica, Log filtrati, Esito lotto/coda, Scheda documento, Report riconciliazione | App `DEV` attiva | Ogni bottone mostra conferma visiva (`✅ Copiato!`) e copia testo ordinato e leggibile negli appunti |
| **`TC-42`** | `v0.1.1` | 🤖 | `★` | Ispezionare il testo copiato da **`📋 Copia Diagnostica`** | API Key di prova salvata | Mostra versione app, schema DB, stato Sync, conteggi documenti e ultimi warning/errori, con **ZERO API Key (`AIza...`) e ZERO password** |
| **`TC-43`** | `v0.1.1` | 🤖 | `★` | In Impostazioni → Sezione 4 (*Log & Diagnostica*), filtrare per `ERROR`, `WARN`, `INFO`, modulo e parola chiave, poi `📋 Copia log filtrati` | Log presenti in `DEV` | Filtro istantaneo e copia delle sole righe filtrate |
| **`TC-44`** | `v0.1.1` | 🤖 | `★` | In Sezione 1 (*Aspetto & UI*), cambiare Tema (`Scuro`/`Chiaro`/`Auto`), Carattere (`Compatto` → `Molto grande 16px`) e Densità tabelle, poi ricaricare (F5) | 2 schede aperte | Preferenze persistenti dopo F5, sincronizzate tra schede, zero bottoni tagliati o testi sovrapposti |
| **`TC-45`** | `v0.1.1` | 🤖 | Completo | In Sezioni 2–3, salvare preferenze AI/soglie, cliccare `✨ Genera alias`, `💾 Crea Backup ora` (e `🔍 Rileva modelli da Google` se online con chiave valida) | App `DEV` attiva | Preferenze salvate correttamente; nuovo file di backup creato in `backups/` |
| **`TC-46`** | `v0.1.1` | 👤 | Completo | **Controllo leggibilità a occhio umano** sul monitor reale dell'ufficio/casa in Tema Chiaro e Scuro + carattere `Grande` | Monitor reale | Contrasto banner `⛔`/`⚠️` ottimo, tabelle comode da leggere senza affaticamento |

---

### Blocco 7 — Sicurezza, Segreti, Sync 2 PC, Blindatura & Licenze/Pagamenti

#### Parte A — Attivi ORA (`v0.1.1`)

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-47`** | `v0.1.0` | 🤖 | `★` | Salvare API Key di prova in `DEV` ed eseguire `⬆️ Esporta verso Sync` in una cartella Sync temporanea | Cartella Sync temporanea | Nel DB locale la chiave ha prefisso `dpapi:` (mai in chiaro); dentro la cartella Sync (`archivio_documenti_sync.db`, `sync_manifest.json`, `sync_settings.json`) **zero tracce** di API Key, password o `device_id` |
| **`TC-48`** | `v0.1.0` | 🤖 | `★` | Esportare verso Sync temporanea, modificare/svuotare il DB `DEV` ed eseguire `⬇️ Importa da Sync` (verificare anche ripristino da backup se DB locale corrotto) | Cartella Sync temporanea | Crea prima un backup automatico in `backups/`, verifica `SHA-256`, ripristina documenti/PDF/regole/template e mantiene intatta la API Key DPAPI locale |
| **`TC-49`** | `v0.1.0` | 🤖 | `★` | **Difese Sync:** (a) alterare 1 byte dello snapshot DB nella cartella Sync; (b) alzare `schema_version` in `sync_manifest.json` | Cartella Sync temporanea | In (a) blocca import per errore `SHA-256` senza toccare i dati locali; in (b) avvisa di aggiornare prima l'app e blocca l'import |
| **`TC-50`** | `v0.1.0` | 👤 | `★` | **Sync reale Casa ↔ Ufficio su Dropbox vero:** modificare 1 dato su PC 1 → `⬆️ Esporta` → attendere Dropbox → aprire PC 2 | 2 PC fisici + Dropbox | PC 2 mostra avviso novità all'avvio → `⬇️ Importa da Sync` allinea tutto lasciando intatta la API Key DPAPI di PC 2 |
| **`TC-51`** | `v0.1.1` | 🤖 | Completo | Eseguire `check_ambiente.py --controllo-segreti`, `pip-audit` e `pip-licenses` | `.venv` dev attiva | Zero segreti/PDF/DB nella cartella codice, zero vulnerabilità critiche note, zero librerie GPL/AGPL |
| **`TC-52`** | `v0.1.0` | 🤖 | Completo | Inviare richiesta di scrittura con header `Origin` esterno o `X-Local-Token` errato | Server `DEV` attivo | Respinta (`403` / `401`) senza alcuna scrittura |

#### Parte B — Pre-Vendita (`v1.0.0` — si attivano allo sviluppo dei moduli commerciali)

| ID | Ver. | Chi | Giro | Azione da eseguire | Kit / Prerequisito | Risultato atteso |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **`TC-53`** | `v1.0.0` | 🤝 | `★` *(v1.0)* | **Blindatura Binaria, Anti-Manomissione, White-Label & Clock Guard (`COM-09/12/13/15`, `MIG-02`):** ispezionare installazione (zero `.py` in chiaro, template ufficiali cifrati); sabotare 1 byte di un file applicativo; spostare data/ora Windows indietro/avanti; verificare `X-Local-Token` obbligatorio + blocco `Host` esterno + SmartScreen/VirusTotal | Build Nuitka + firma digitale | Nessun sorgente leggibile; app manomessa **si blocca subito** all'avvio (`SHA-256`); *Clock Guard* segnala il salto orologio senza rompere Sync/backup; zero blocchi antivirus/SmartScreen |
| **`TC-54`** | `v1.0.0` | 🤝 | `★` *(v1.0)* | **Licenze d'Uso, Moduli & "Licenze Fantasma" (`COM-05`):** attivare su 2 PC (OK) + blocco 3° PC; uso offline nel *grace period* (`Ed25519`); blocco/sblocco moduli per piano; disinstallazione online libera slot (`2/2 → 1/2`); simulazione **PC morto/formattato (*licenza fantasma*)** → rilascio/revoca slot; a licenza scaduta: blocco AI ma **pieno export/lettura dei dati** | Chiave test 2 PC + Windows Sandbox | Ogni limite/sblocco funziona con precisione; nessuna postazione resta bloccata in caso di guasto PC; dati sempre esportabili dal cliente |
| **`TC-55`** | `v1.0.0` | 👤 | `★` *(v1.0)* | **Pagamenti, Rinnovi, EULA Obbligatorio & Rimborsi (`COM-06`, `COM-16`):** acquisto test in Sandbox Paddle/Stripe → chiave automatica + email; rinnovo automatico; disdetta / pagamento fallito; bonifico B2B con attivazione admin 1-clic; verifica doppia spunta EULA + clausole (foro competente, manleva, rimborsi); procedura rimborso/revoca | Account Sandbox Paddle/Stripe | Flusso completo automatico senza errori manuali; prova legale dell'accettazione contratto registrata |

---

### Blocco 8 — Segnaposto Moduli Futuri (`v0.2.0` → `v1.0.0+`)

*(Da espandere in singoli `TC-56+` appena ciascun modulo entra in specifica.)*
- **`v0.2.0` — Ingressi Automatici:** FatturaPA XML & P7M (100% locale, costo `0 €`, testata/righe/IVA/scadenze/DDT), Cartella Osservata (*Watch Folder*), Email/PEC IMAP (password cifrate DPAPI escluse dal Sync).
- **`v0.3.0` — Riconciliazione Avanzata, Articoli & Bobine:** incrocio riga-per-riga DDT↔Fatture/NC/Resi/Conti Visione, Storico Prezzi Fornitori + avvisi aumenti anomali, Registro Bobine.
- **`v0.4.0` — Cantieri/Commesse & Offerte/Listini:** assegnazione DDT/righe/bobine a cantiere (anche da `nota_a_mano`), consuntivo commessa, confronto listini/offerte.
- **`v0.5.0` — Esportazioni & Scalabilità:** Excel multi-foglio, CSV gestionale/commercialista, PDF riepilogativi, ZIP Sync/backup, pulizia automatica `logs`, paginazione su grandi archivi.
- **`v1.0.0+` — Ecosistema:** Guida interattiva (`COM-14`), Apple macOS `.dmg` + Keychain (`COM-10`), `LAN_SERVER` / PostgreSQL, moduli `MOD-01..04`.

---

## 4. Inventario Completo del "Kit di Collaudo" (sempre FUORI da Git!)

Percorso standard consigliato su entrambi i PC (Casa e Ufficio): **`C:\Collaudo_Archivio_Kit\`** *(mai dentro `C:\Sviluppo\Archivio_Documenti\`!)*.

### A. File Tecnici Sintetici (`C:\Collaudo_Archivio_Kit\sintetici\`)
Si rigenerano identici in 2 secondi lanciando:
```powershell
.\.venv\Scripts\python.exe dev\genera_kit_collaudo.py
```
Produce automaticamente:
1. `01_corrotto.pdf` (`TC-08`)
2. `02_vuoto.pdf` (`TC-08`)
3. `03_protetto_password.pdf` — password: `collaudo123` (`TC-08`)
4. `04_volantino_non_pertinente.pdf` (`TC-10`)
5. `05_regola_scarta_locale.pdf` — contiene parola chiave `CATALOGO_PROMO_TEST` (`TC-10`)
6. `06_scansione_pura_con_creationdate.pdf` (`TC-11`)
7. `07_scansione_mista_qualita.pdf` — 4 pagine: buona, bianca, scura/bassa ris., ruotata (`TC-12`)
8. `08_lotto_3_date\` — `a_marzo.pdf`, `b_gennaio.pdf`, `c_febbraio.pdf` (`TC-13`)
9. `09_plico_grande_30_pagine.pdf` (`TC-14`)
10. `10_doc_ambiguo_senza_trasporto.pdf` (`TC-28`)
11. `11_ddt_spezzato_pag1.pdf` + `12_ddt_spezzato_pag2_orfana.pdf` (`TC-35`)
12. `13_set_35_template_finti.json` (`TC-21`)

### B. Documenti Reali d'Ufficio (`C:\Collaudo_Archivio_Kit\reali\` — privati, MAI su GitHub!)
- `R01_plico_scanner_reale.pdf` — plico vero dallo scanner con almeno 1 retro bianco (`TC-16`)
- `R02_ddt_nativo.pdf` — DDT/Fattura PDF nativo di un tuo fornitore (`TC-17`, `TC-19`)
- `R03_ddt_scansionato_reale.pdf` — DDT cartaceo scansionato, ideale con scritta a matita a margine (`TC-17`, `TC-21`, `TC-23`)
- `R04_fattura_estera.pdf` — fattura UE o Extra-UE (`USD`/`GBP`/`CHF`) (`TC-23`)
- `R05_ddt_cavi_molt1000_bobina.pdf` — DDT reale con prezzo `/1000` (o `/100`), sconto in cascata e codice bobina numerico (`TC-25`, `TC-26`, `TC-29`)
- `R06a_ddt_cieco.pdf` — DDT cieco senza prezzi (`TC-24`)
- `R06b_ddt_multipagina.pdf` — DDT reale su più pagine (`TC-24`)
- `R07_fattura_collegata_a_ddt.pdf` — Fattura che richiama uno dei DDT sopra (`TC-40`)

---

## 5. Storico Verbali di Collaudo

*(Aggiungere una riga per ogni sessione di collaudo eseguita prima o dopo un rilascio.)*

| Data | Versione | Tipo Giro | PC | Eseguito da | Esito | Note / Difetti emersi |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 2026-12-26 | `v0.1.1` | Giro Rapido `★` *(UI Chrome)* | Casa (`DEV 8766`) | 🤖 `[AGENT-DEV]` | **✅ PASS (dopo 4 fix)** | **PASS:** `TC-04`, `TC-18`, `TC-31`, `TC-37`, `TC-40`–`TC-45` (0 errori JS, 0 errori HTTP). Trovati e risolti subito 4 difetti UI reali (Modifica+Versioni/Rollback in `/regole`, CSS checkbox in `/impostazioni`, aggiornamento live `Ultimo backup:`, svuotamento form `/fornitori`). Da completare con drag&drop manuale: `TC-08..TC-15` (`/ingresso`) + test `👤` (`TC-02/03`, `TC-16`, `TC-50`) e file reali `R01..R07`. |
| 2026-12-27 | `v0.1.1` | Giro Rapido `★` + Completo *(Sintetici + 8 Fatture + 2 Plichi 63 pag. reali)* | Casa (`DEV 8766`) | 🤝 `[MISTO]` | **✅ PASS (dopo 12 fix reali + 44/44 test auto)** | **PASS:** `TC-01`, `TC-08`–`TC-17`, `TC-19`, `TC-23`–`TC-28`, `TC-35`, `TC-40` (0 errori JS, 0 errori HTTP; 8/8 fatture Amazon/UE a 0,00 € di scarto; foglio bianco pag. 12 scartato a 0 €; anteprima PDF inline; 14 note a matita lette + nota per `MOD-01` lista chiusa cantieri). Risolti e ri-verificati dal vivo 12 difetti reali: banner + auto-refresh `/ingresso`, PDF `inline`, filtro modelli AI `omni`/`image`, barra avanzamento veritiera `LETTURA X/N`, moltiplicatori `/1000`/`/100` prescalati (`#35` `232.400 € → 694,73 € OK`), sconti `"-30,00 -10,00"` (`#28` `47,41 € OK`), guardie `"100,00"`/`"22,00"` (`#58`/`#57` `OK`), `DDT CIECO` deterministico (`#62`), Regola 4 OCR, stopword template (`#1 COMOLI` vs falso `#5`), date OCR fuori scala, euristica `PLICO` Epson OCR, auto-promozione `SQUADRATURA → OK` su `PUT`. Da completare lato `👤`: installazione/aggiornamento `.exe` con antivirus (`TC-02`, `TC-03`) e Sync 2 PC (`TC-50`). |
| 2026-12-29 | `v0.1.2` | Collaudo UI/UX Microsoft Edge Dark *(Blocco A + Blocco B)* | Casa (`DEV 8766`) | 👤 `[UTENTE]` + 🤖 `[AGENT-DEV]` | **✅ PASS (60/60 test auto, JS 15/15, Ruff OK)** | **PASS su Edge Dark** dopo applicazione e verifica dei fix Blocco A (`#1`, `#2` `x/y pag.` dinamico, `#3` dropdown floating + top sidebar compatta `DEV`/`»` + cornice `DEV` dolce, `#4`, `#6`, `#8` `+ Aggiungi riga` a destra dei tab + footer contestuale a piena altezza, `#9`, `#10`, `#14` badge `AI`/`DB` separati), fix persistenza font/preferenze UI, allineamento `.alert-note-msg`, e Blocco B (`#5` Bobina auto+toggle, `#7` `textarea` note auto-resize con tetto `132px` senza maiuscolo forzato, `#11` Comoli verificata, `#12` rimandata a `v0.2.0`, `#13` Excel contestuale in `/documenti`). Restano da chiudere lato Quality Gate pre-`v0.2.0`: `TC-02`/`TC-03` e `TC-50` di `v0.1.1`. |
