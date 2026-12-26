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
| — | — | *(Pronto per le tue idee di moduli futuri: scrivi `Promemoria ...` in chat!)* | — | — |

---

## ✨ Funzioni e Migliorie per Archivio Documenti
*(Idee per migliorare l'uso quotidiano, da valutare nelle prossime versioni.)*

| Data | ID | Idea | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| — | — | *(Nessuna nota ancora: scrivi `Promemoria ...` per aggiungerla al volo)* | — | — |

---

## 💼 Prodotto Commerciale, Licenze, Database & Clienti
*(Idee e requisiti per la commercializzazione in Italia/UE.)*

| Data | ID | Idea / Requisito | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| 2026-12-26 | `COM-01` | **Scalabilità DB e Garanzie Commerciali (SQLite → PostgreSQL)** | Edizione Desktop garantita fino a ~100.000 doc (15–20 anni PMI) con pulizia automatica `logs`, ZIP su sync/backup e paginazione+indici; tenere `backend/storage/` separato per futura Edizione Server multi-utente (3+ operatori simultanei) su PostgreSQL. | `PROMOSSA_IN_ROADMAP` |
| 2026-12-26 | `COM-02` | **Installer `.exe` professionale con Inno Setup** | Verso `v1.0.0`, trasformare il file `.cmd` in un vero `Setup_ArchivioDocumentiPro.exe` con procedura guidata Windows, icona e disinstallazione pulita (licenza permissiva). | `IDEA` |

---

## 🛠️ Postazione, Officina, Backup & Strumenti
*(Migliorie per l'ambiente di sviluppo `C:\Sviluppo`, Casa ↔ Ufficio e sicurezza.)*

| Data | ID | Promemoria | Analisi breve e collegamenti | Stato |
| :--- | :--- | :--- | :--- | :---: |
| 2026-12-26 | `DEV-01` | **Aggiornamento NAS per backup automatico 3-2-1** | NAS aziendale attualmente da aggiornare; una volta pronto, usare l'opzione `[2]` di `dev/kit_emergenza_pc/03_backup_emergenza.bat` in aggiunta a Dropbox Business e chiavetta USB. | `IDEA` |
| 2026-12-26 | `DEV-02` | **Valutazione futura plugin MCP (GitHub / Context7)** | Oggi postazione tenuta leggerissima senza plugin esterni; valutare a tempo debito solo se/quando serviranno per Release GitHub o documentazione librerie aggiornate. | `IDEA` |
| 2026-12-26 | `DEV-03` | **Migliorare scelta cartella Dropbox in `03_backup_emergenza.bat`** | Su Dropbox Business il percorso locale spesso include il nome azienda (es. `Dropbox (Azienda)`) o un disco personalizzato: prevedere rilevamento automatico da `info.json` di Dropbox e/o finestra grafica Windows *"Sfoglia cartelle"* (anche per salvare la scelta preferita così non va reinserita). | `DA_ANALIZZARE` |
