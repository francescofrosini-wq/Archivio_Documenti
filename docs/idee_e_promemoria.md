# Taccuino delle Idee & Promemoria — Ecosistema Archivio Documenti Pro

> **Come funziona questo file:**
> Ogni volta che in chat scrivi **`Promemoria ...`**:
> - se è un'**idea generale o un nuovo modulo futuro**, viene analizzata e aggiunta qui nella categoria corretta;
> - se riguarda un **progetto / modulo / versione specifica**, viene inserita direttamente nelle **note da analizzare** di quel progetto (es. `docs/specifica_vX.Y.Z.md`).
>
> **Stati ammessi:** `IDEA` | `DA_ANALIZZARE` | `PROMOSSA_IN_ROADMAP` | `ARCHIVIATA`.
> *(Questo file non entra mai nell'installer distribuito ai clienti.)*

---

## 🧩 Nuovi Moduli da Agganciare ad Archivio Documenti
*(Idee di moduli/progetti collegati che condividono database, anagrafiche, Sync 2 PC e installer unico.)*

| Data | ID | Idea / Modulo | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| 2026-12-26 | `MOD-01` | **Cantieri, Materiali (DDT/Magazzino), Ore & Collaboratori + Pre-Fattura** | Sostituisce il foglio Excel su Drive: anagrafica Clienti → più Cantieri/luoghi; DDT assegnabile intero, riga-per-riga o a quantità parziale (con allerta su righe `DA_ASSEGNARE` per non perdere soldi tra lavori di 1–2 mesi e urgenze); prelievi da Magazzino; gestione ore proprie + collaboratori/fratelli + tempi grossista; doppia vista *Interno reale* vs *Consuntivo Pre-Fattura pulito* (descrizioni semplificate e ore aggiustate pronte per il gestionale fatture). | `IDEA` |
| 2026-12-26 | `MOD-02` | **Diario Vocale Rapido da Telefono (PWA Privacy-Safe — Focus Legale Dipendenti)** | Modulo opzionale futuro per dettare a fine lavoro cliente, luogo, ore (proprie/collaboratori), materiali e note. **⚠️ Approfondimento legale obbligatorio prima della progettazione se dato in mano ai DIPENDENTI:** sviscerare a fondo Art. 4 Statuto dei Lavoratori (L. 300/1970, strumento di lavoro vs controllo a distanza), GDPR (la voce è dato personale/biometrico, il consenso del dipendente NON basta come base giuridica), Decreto Trasparenza e AI Act / L. 132/2025. Vincoli tecnici preventivi: zero GPS, zero registrazione continua, trascrizione immediata con cancellazione dell'audio originale, nessuna valutazione automatica del dipendente, modello di informativa/regolamento aziendale redatto da giuslavorista prima del rilascio. | `DA_ANALIZZARE` |
| 2026-12-26 | `MOD-03` | **Ricerca Quote Mercato ERP Impiantisti + Connettori di Esportazione** | Analisi di mercato sui gestionali/ERP più usati da elettricisti, idraulici e artigiani italiani (es. Danea Easyfatt, Fatture in Cloud, TeamSystem, Zucchetti, Perfetto, Mexal) e loro formati di import/API, per costruire connettori mirati sui top 3–4 software del nostro target. | `IDEA` |
| 2026-12-26 | `MOD-04` | **Multi-Utente & Multi-Azienda (Isolate o Collaboranti su Cantieri)** | Supporto per gruppi con più aziende/P.IVA (es. impresa edile + elettricista + idraulico + imbianchino, oppure fratelli/soci con ditte separate): di base **archivi fiscali e documenti rigorosamente separati** per singola azienda (`azienda_id` / profili separati, visibilità isolata), con opzione futura di **collaborazione controllata** su cantieri/documenti condivisi esplicitamente (da verificare sul piano operativo/fiscale e privacy). | `IDEA` |

---

## ✨ Funzioni e Migliorie per Archivio Documenti
*(Idee per migliorare l'uso quotidiano, da valutare nelle prossime versioni.)*

| Data | ID | Idea | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| 2026-12-26 | `MIG-01` | **Lettura opzionale note a matita (`nota_a_mano`) sui DDT scansionati** | Quando l'artigiano scrive a matita sul bordo del DDT il cliente o il cantiere (per tutto il DDT o a fianco di singole righe), far estrarre a Gemini un campo `nota_a_mano` per pre-proporre l'assegnazione cantiere in `MOD-01`. | `IDEA` |

---

## 💼 Prodotto Commerciale, Licenze, Database & Clienti
*(Idee e requisiti per la commercializzazione in Italia/UE.)*

| Data | ID | Idea / Requisito | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| 2026-12-26 | `COM-01` | **Scalabilità DB e Garanzie Commerciali (SQLite → PostgreSQL)** | Edizione Desktop garantita fino a ~100.000 doc (15–20 anni PMI) con pulizia automatica `logs`, ZIP su sync/backup e paginazione+indici; tenere `backend/storage/` separato per futura Edizione Server multi-utente (3+ operatori simultanei) su PostgreSQL. | `PROMOSSA_IN_ROADMAP` |
| 2026-12-26 | `COM-02` | **Installer `.exe` professionale con Inno Setup** | Adottato già da `v0.1.1` (`installer/archivio_setup.iss` + `Setup_ArchivioDocumentiPro_vX.Y.Z.exe`) per eliminare falsi positivi antivirus Kaspersky; verso `v1.0.0` integrare compilazione binaria Nuitka + firma digitale *Code Signing*. | `PROMOSSA_IN_ROADMAP` |
| 2026-12-26 | `COM-03` | **Vendita a Pacchetti/Moduli + Servizio Template Condiviso + Co-finanziamento** | Modello commerciale modulare (Base / Pro / pacchetti a scelta) + servizio a prezzo onesto per creare template DDT dei fornitori richiesti dai clienti (template poi condivisi nella libreria per tutti = fossato anti-concorrenza) + personalizzazioni richieste dai clienti a prezzo agevolato che entrano nel prodotto per tutti. | `IDEA` |
| 2026-12-26 | `COM-04` | **Confine Legale & Blindatura Privacy (NO ERP Fiscale / GDPR / AI Act)** | Il software resta **solo supporto operativo** a monte del gestionale esistente: **mai** invio SdI, **mai** conservazione sostitutiva fiscale, **mai** fatturazione/pagamenti automatici (sempre *Human-in-the-Loop*). Architettura Local-First + BYOK (con avviso esplicito piano Google API Pay-As-You-Go per privacy aziendale), DDT anonimizzati/cancellati per servizio template, contratto EULA da legale IT + RC Professionale prima di `v1.0`. | `IDEA` |
| 2026-12-26 | `COM-05` | **Gestione Licenze (Generazione, Attivazione, Moduli & Rinnovi)** | Sistema professionale separato dai pagamenti: chiavi di licenza firmate crittograficamente (`Ed25519`, funzionanti anche offline per giorni), limiti PC (es. 2 postazioni), abilitazione singoli pacchetti/moduli e proroga automatica al rinnovo senza reinstallare. Soluzioni valutate: **Keygen.sh** (gratis fino a 100 utenti attivi, poi \$99/mese o self-hosted EU) oppure **Cryptlex** (~\$50–100/mese). | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-06` | **Pagamenti, Incassi, Rinnovi & Fatturazione (Italia B2B + Europa)** | Due canali da integrare con il server licenze via webhook: (1) **Paddle** (Merchant of Record, 5% + \$0,50 a transazione, zero fisso mensile — incassa e versa automaticamente IVA in tutta Europa/mondo); (2) per artigiani italiani B2B che vogliono **bonifico + fattura elettronica SdI italiana**, prevedere flusso **Stripe Billing** o fattura dal proprio gestionale + attivazione/rinnovo licenza in 1 clic dal pannello admin. | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-07` | **Canali di Rilascio Beta / Test (Clienti Pilota / Early Access)** | Separazione rigida tra canale **Ufficiale (`Stable`)** e canale **Test (`Beta / Early Access`)** per provare novità con clienti pilota selezionati (magari a prezzo agevolato) senza toccare i clienti ufficiali: versioni marcate (`v1.2.0-beta.1`), attivazione solo su scelta volontaria, backup DB automatico prima dell'aggiornamento beta e possibilità di tornare alla versione stabile in 1 clic (es. via **GitHub Releases** + updater separato per canale). | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-08` | **Console Lato Produttore: Telemetria Errori, Ticket Assistenza & Email Automatiche** | **Separazione totale:** il software del cliente NON contiene mai la console del produttore; invia solo (e **solo con consenso opt-in**) dati tecnici anonimizzati (*crash/errori*, versione app, pulizia automatica nomi/percorsi/P.IVA lato client — mai DDT/PDF) verso la tua console privata in UE. Stack EU/GDPR consigliato: **Telemetria errori** → **Sentry EU (Francoforte)** (gratis fino a 5.000 errori/mese, poi ~\$26/mese) o **GlitchTip EU** (~\$15/mese o self-hosted); **Email transazionali** (chiavi licenza, scadenze, fatture) → **Brevo** (Francia/EU, 300 email/giorno gratis, poi ~\$9/mese); **Ticket assistenza** → **Zammad** (Germania/EU, da €7/agente/mese o self-hosted) o **Crisp** (Francia/EU, da \$45/mese flat). | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-09` | **Blindatura Integrità & Protezione Anti-Manomissione File Cliente** | In distribuzione commerciale (`v1.0.0`): mai sorgenti `.py` modificabili col Blocco Note. Backend compilato in eseguibile binario (**Nuitka**) in `C:\Program Files\` (protetto da Windows), **firma digitale (*Code Signing*)**, controllo hash `SHA-256` all'avvio (se anche 1 carattere è alterato il programma si ferma prima di eseguire operazioni contabili), `PRAGMA integrity_check` su SQLite con ripristino automatico da backup sano + clausola di manleva per manomissioni nel contratto EULA. | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-10` | **Versione Apple (macOS `.dmg` + Ecosistema iOS/iPadOS)** | L'architettura Python + FastAPI + HTML/JS è già al 95% compatibile con Mac. Differenze minime da isolare: cifratura segreti tramite **macOS Keychain** (gemello di `secrets_dpapi.py`), cartella dati `~/Library/Application Support/ArchivioDocumentiPro`, installer `.dmg` firmato e notarizzato con **Apple Developer Program (\$99/anno)** (build anche via GitHub Actions macOS o Mac Mini dedicato). | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-11` | **App Smartphone Ufficiale senza Forzature (PWA → Play Store & App Store)** | **Divieto assoluto** di `.apk` fuori store o *"Sorgenti sconosciute"* su Android. Percorso in 2 fasi per `MOD-02`: (1) **PWA ufficiale** (Chrome Android / Safari iPhone, icona in Home senza forzature né avvisi virus, offline-first + ponte HTTPS GDPR-safe); (2) pubblicazione ufficiale su **Google Play Store (\$25 una tantum)** e **Apple App Store (incluso nei \$99/anno)** riutilizzando lo stesso codice HTML/JS avvolto in **Capacitor**. | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-12` | **Pulizia *White-Label* Pre-Consegna (Zero Tracce di Sviluppo/AI)** | Controllo automatico pre-build prima di ogni pacchetto cliente (`v1.0.0`): escludere al 100% cartelle/file interni (`GEMINI.md`, `CODA_LAVORI.md`, `docs/`, `dev/`, `tests/`, `.git/`), rimuovere commenti interni di sviluppo e lasciare visibili esclusivamente nome prodotto, marchio aziendale e contatti di supporto del titolare. | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-13` | **Protezione Anti-Copia Codice, Prompt & Libreria Template Ufficiali** | Difesa combinata contro agenti AI e concorrenti: backend compilato in codice macchina C nativo (**Nuitka**), frontend JS minificato/offuscato, e **template ufficiali dei fornitori distribuiti in pacchetto cifrato decifrati solo in RAM** (mai scritti in chiaro nel SQLite del cliente né esposti come testo in UI: il cliente vede solo *"✅ Template Ufficiale Attivo"*). Opzione futura per protezione massima: orchestrazione prompt/template su mini-server europeo legato alla licenza. | `DA_ANALIZZARE` |
| 2026-12-26 | `COM-14` | **Guida Utente Interattiva *"Clicca qui"* Anti-Copia (Zero Ricetta Interna)** | Niente manuali tecnici che rivelino algoritmi, guardie matematiche, filtri interni o funzionamento dei template. Inserire invece dentro l'app un **tour guidato interattivo passo-passo** (fumetti sui bottoni veri al primo avvio + tasto `? Guida`) e micro-esempi visivi operativi (*"Come unire un DDT su 2 pagine"*, *"Come sistemare una squadratura"*): facilissimo per l'artigiano, inutile per un concorrente che voglia clonare il motore. | `DA_ANALIZZARE` |

---

## 🛠️ Postazione, Officina, Backup & Strumenti
*(Migliorie per l'ambiente di sviluppo `C:\Sviluppo`, Casa ↔ Ufficio e sicurezza.)*

| Data | ID | Promemoria | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| 2026-12-26 | `DEV-01` | **Aggiornamento NAS per backup automatico 3-2-1** | NAS aziendale attualmente da aggiornare; una volta pronto, usare l'opzione `[2]` di `dev/kit_emergenza_pc/03_backup_emergenza.bat` in aggiunta a Dropbox Business e chiavetta USB. | `IDEA` |
| 2026-12-26 | `DEV-02` | **Valutazione futura plugin MCP (GitHub / Context7)** | Oggi postazione tenuta leggerissima senza plugin esterni; valutare a tempo debito solo se/quando serviranno per Release GitHub o documentazione librerie aggiornate. | `IDEA` |
| 2026-12-26 | `DEV-03` | **Migliorare scelta cartella Dropbox in `03_backup_emergenza.bat`** | Implementato rilevamento automatico da `info.json` di Dropbox (Business + Personal) + finestra grafica Windows *"Sfoglia cartelle"* + fix sintassi batch. | `ARCHIVIATA` |
