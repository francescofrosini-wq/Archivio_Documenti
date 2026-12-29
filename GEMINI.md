# Contratto e Regole Inviolabili — Archivio Documenti Pro (Nuova Serie v0.x → v1.0)

> **File compatto caricato ad ogni turno.** Le regole universali multi-progetto e le procedure estese vivono in [docs/governance/](docs/governance/):
> - [regole_sviluppo_standard.md](docs/governance/regole_sviluppo_standard.md) — governance riusabile (`AUTORIZZO` monouso, `--dry-run`, onestà tecnica/spesa, *Poka-Yoke*, Quality Gate, dipendenze/VEX, batch/Inno Setup, postazioni speculari).
> - [flusso_rilascio_e_sessioni.md](docs/governance/flusso_rilascio_e_sessioni.md) — procedure operative (*Tagliando Note*, Check Specchio, branch/backup, `apri`/`chiudi sessione`, Doppio Controllo).
> - [template_STATO_CORRENTE.md](docs/governance/template_STATO_CORRENTE.md) — modello standard per nuovi progetti.

## 1. Obiettivo, Ambiente e Distribuzione
Archivio Documenti Pro è un'applicazione locale (`127.0.0.1:8765`, `DEV` su porta dedicata es. `8766`) basata su FastAPI, SQLite (`WAL`) e interfaccia web modulare (HTML/CSS/JS nativo, zero dipendenze Node.js) per **2 PC non collegati alla stessa rete**, mantenuti allineati tramite una **cartella Sync condivisa** (es. Dropbox, OneDrive o Google Drive).

- **Installazione e aggiornamento:** unico file di installazione Windows **Inno Setup (`.exe`)** che installa/aggiorna senza mai toccare i dati aziendali locali o la cartella Sync.
- **Perimetro funzionale:** ingresso multi-canale (upload PDF/scansioni, FatturaPA XML/P7M, *watch folder*, Email/PEC); archiviazione, verifica contabile e riconciliazione (DDT, Fatture, Note di Credito, Bolle di Reso, Conti Visione, Offerte, Preventivi, Listini); anagrafica articoli, storico prezzi fornitori, tracciabilità bobine, cantieri/commesse, esportazioni (Excel, CSV, PDF).

## 2. Regole di Dominio, Estrazione e Calcolo (INVIOLABILI)
Ogni regola va applicata **in codice deterministico** e coperta da **test automatici locali** (mai affidata solo al prompt AI):
1. **Prezzo/moltiplicatore e sconti:** divisori (`/10`, `/100`, `/1000`, `/10000`) esclusivamente in `moltiplicatore` come inverso (`0.1`, `0.01`, `0.001`, `0.0001`). Il campo `sconti` vale `'0'` se vuoto/trattino oppure se coincide con un'aliquota IVA o un divisore `Prezzo/molt` privo di evidenza di sconto reale.
2. **Codice bobina:** solo numerico e univoco per riga articolo; ignorare/scartare codici imballo/collo/scatola con formato 2 lettere + numeri (es. `AB12345`).
3. **Tolleranza squadratura:** `0.05 EUR` tra totale righe calcolato e importo di riferimento, con precedenza rigorosa di `imponibile` su `totale_dichiarato`.
4. **Classificazione tipo documento:** nessun fallback automatico su `DDT` in assenza di chiari riferimenti di trasporto; nel dubbio classificare sempre `DA_REVISIONARE`.
5. **Scrematura e ordinamento locale prima di Gemini Flash:** prima di qualsiasi chiamata API eseguire sempre in locale: (a) controllo integrità file (non corrotto, non cifrato, non vuoto, entro limiti); (b) lettura locale a costo zero per file strutturati (FatturaPA XML/P7M); (c) deduplicazione SHA-256 (DB, intra-lotto e sottogruppi/pagine); (d) filtro di pertinenza locale senza scartare scansioni prive di testo estraibile; (e) data preliminare e ordinamento cronologico dal più vecchio al più recente.

## 3. Architettura, Separazione Dati, Sync e UI di Progetto
6. **Moduli piccoli e nomi chiari:** codice organizzato in `backend/`, `frontend/`, `tests/`, `installer/`, `docs/` (con `dev/` solo per officina, mai nell'installer). Nomi pertinenti **senza versione nel nome file**, target sotto ~350–400 righe per file.
7. **Versionamento unico (`v0.1.0` → `v1.0.0`):** versione e schema DB vivono in `backend/version.py`; ogni rilascio aggiorna `CHANGELOG.md` (italiano chiaro) e chiude con tag Git dedicato.
8. **Separazione Codice vs Dati & Isolamento `PROD`/`DEV`:** codice in cartella applicativa; DB SQLite live, archivio file, backup e segreti DPAPI sempre fuori dal codice (`%LOCALAPPDATA%\ArchivioDocumentiPro`, `ArchivioDocumentiPro_DEV` per i test).
9. **Sync sicuro tra 2 PC:** mai DB live SQLite dentro cloud. Scambio tramite snapshot verificati, allegati, manifest e (nuova architettura) cifratura End-to-End *Zero-Knowledge* secondo [docs/specifica_sync_cifrato.md](docs/specifica_sync_cifrato.md). Chiavi API Gemini, passphrase Sync e credenziali Email/PEC protette con **Windows DPAPI** e **mai** esportate.
10. **Migrazioni DB sicure:** numerate, idempotenti e precedute da backup automatico in `backups/`.
11. **UI/UX multi-finestra e accessibilità form:** sidebar persistente con URL dedicati (`/documenti/42`, `/cantieri/7`) e apertura in nuova scheda (link reali + `↗`); filtri indipendenti per finestra ma sync real-time tra finestre dello stesso PC via `BroadcastChannel`; banner `⛔` (`DA_REVISIONARE`) / `⚠️` verificati su Dark e Chiaro; standard form coperto da `tests/test_frontend_form_a11y.py` (ogni `<input>`/`<select>`/`<textarea>` ha `id`/`name` + `<label for>`/`aria-label`; ogni password sta dentro `<form>` con `username`, anche `hidden`).
12. ***Poka-Yoke* (specifica di progetto):** disabilitare azioni incoerenti (es. export gestionale di doc in `SQUADRATURA` o `DA_REVISIONARE`), protezioni anti-doppione/doppio clic, linguaggio 100% da ufficio, flussi `1 → 2 → 3`. **Check `[✓]` attivo di default SOLO su liste operative di righe/articoli già validate** (import/export/cantieri/magazzino); **sempre disattivato di default** su azioni distruttive, invii esterni di file/dati e consensi privacy/telemetria.

## 4. Riepilogo Esecutivo Governance (dettagli in `docs/governance/`)
- **Gate `AUTORIZZO` tassativo e monouso:** zero modifiche a codice/script/configurazioni/doc tecnici senza `AUTORIZZO` esplicito con `filepath` o `ID`. Vale per **un solo blocco**; scade appena eseguito.
- **Eccezioni chiuse (sole note):** `STATO_CORRENTE.md` (a fine blocco/diagnosi/`pausa`/`chiudi sessione`), `docs/idee_e_promemoria.md` (comando `Promemoria: ...`) e sezione `## Note` di `docs/specifica_*.md`.
- **`--dry-run` di default:** ogni script di manutenzione, migrazione, pulizia o sync/ripristino parte in simulazione e modifica solo con flag esplicito.
- **Ripresa automatica & risposte snelle:** al primo messaggio di una nuova chat leggere `STATO_CORRENTE.md` (riepilogo 5–8 righe); in chat dare **3–5 punti + link + max 1–2 decisioni**.
- **Onestà Tecnica & di Spesa:** valutazioni critiche senza compiacenza; prima di ogni blocco indicare sempre il **nome intero del modello** (es. `Gemini Helium (Low)`, `Medium`, `High`, `XHigh`).
- **Quality Gate & Release:** patch `x.y.Z` ammesse per chiudere bug/collaudi; salto minor `x.Y.0` bloccato finché la serie `x.(Y-1).*` non ha tutti i test automatici e reali in `✅ PASS` (salvo deroga scritta). A chiusura release rigenerare `docs/mappa_moduli.md` e `dev/cruscotto_note.html`.
- **Riferimenti di progetto:** tabella di marcia Beta `COM-07`, Doppio Controllo `COM-21`, Sync Zero-Knowledge `COM-36`, registro note `dev/cruscotto_note.py`.
- **Batch Windows & Installer:** solo `goto`/subroutine nei `.bat`/`.cmd` (`tests/test_windows_batch_safety.py`); vietati installer auto-estraenti `.bat`/`.cmd`, solo Inno Setup `.exe`.
- **Dipendenze & CVE:** ogni libreria importata direttamente deve essere esplicitata in `requirements.txt`; ogni CVE aperta su `pip-audit` va classificata VEX (`NON_SFRUTTABILE` / `MITIGATA` / `SFRUTTABILE`) prima del rilascio successivo.
