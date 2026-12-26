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
| 2026-12-26 | `MOD-02` | **Diario Vocale Rapido da Telefono (PWA Privacy-Safe)** | Modulo opzionale futuro per dettare a fine lavoro cliente, luogo, ore (proprie/collaboratori), materiali e note. Requisiti privacy rigorosi: zero GPS, zero sorveglianza dipendenti, zero file audio salvati (solo testo volontario del titolare sincronizzato in Inbox/Sync), da attivare solo dopo check legale pre-`v1.0`. | `IDEA` |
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
| 2026-12-26 | `COM-02` | **Installer `.exe` professionale con Inno Setup** | Verso `v1.0.0`, trasformare il file `.cmd` in un vero `Setup_ArchivioDocumentiPro.exe` con procedura guidata Windows, icona e disinstallazione pulita (licenza permissiva). | `IDEA` |
| 2026-12-26 | `COM-03` | **Vendita a Pacchetti/Moduli + Servizio Template Condiviso + Co-finanziamento** | Modello commerciale modulare (Base / Pro / pacchetti a scelta) + servizio a prezzo onesto per creare template DDT dei fornitori richiesti dai clienti (template poi condivisi nella libreria per tutti = fossato anti-concorrenza) + personalizzazioni richieste dai clienti a prezzo agevolato che entrano nel prodotto per tutti. | `IDEA` |
| 2026-12-26 | `COM-04` | **Confine Legale & Blindatura Privacy (NO ERP Fiscale / GDPR / AI Act)** | Il software resta **solo supporto operativo** a monte del gestionale esistente: **mai** invio SdI, **mai** conservazione sostitutiva fiscale, **mai** fatturazione/pagamenti automatici (sempre *Human-in-the-Loop*). Architettura Local-First + BYOK (con avviso esplicito piano Google API Pay-As-You-Go per privacy aziendale), DDT anonimizzati/cancellati per servizio template, contratto EULA da legale IT + RC Professionale prima di `v1.0`. | `IDEA` |

---

## 🛠️ Postazione, Officina, Backup & Strumenti
*(Migliorie per l'ambiente di sviluppo `C:\Sviluppo`, Casa ↔ Ufficio e sicurezza.)*

| Data | ID | Promemoria | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| 2026-12-26 | `DEV-01` | **Aggiornamento NAS per backup automatico 3-2-1** | NAS aziendale attualmente da aggiornare; una volta pronto, usare l'opzione `[2]` di `dev/kit_emergenza_pc/03_backup_emergenza.bat` in aggiunta a Dropbox Business e chiavetta USB. | `IDEA` |
| 2026-12-26 | `DEV-02` | **Valutazione futura plugin MCP (GitHub / Context7)** | Oggi postazione tenuta leggerissima senza plugin esterni; valutare a tempo debito solo se/quando serviranno per Release GitHub o documentazione librerie aggiornate. | `IDEA` |
| 2026-12-26 | `DEV-03` | **Migliorare scelta cartella Dropbox in `03_backup_emergenza.bat`** | Implementato rilevamento automatico da `info.json` di Dropbox (Business + Personal) + finestra grafica Windows *"Sfoglia cartelle"* + fix sintassi batch. | `ARCHIVIATA` |
