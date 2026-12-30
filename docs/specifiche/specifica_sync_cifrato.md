# Specifica Standard Globale — Schema Cartelle PC & Sync 2 PC Cifrato (Zero-Knowledge)

> **Stato:** **v2 — Implementata su branch `feat/sync-cifrato` (`backend/storage/sync/`, `v0.1.4`, `SCHEMA_VERSION = 6`)** — in attesa di **`COM-21`** reale sul codice Sync cifrato e collaudo 2 PC su `PC Ufficio`.
> **Ambito:** **Globale multi-progetto** (valida per `Archivio_Documenti`, `Archivio_BackOffice`, `Rapportini` e qualsiasi futuro progetto locale/multi-PC).
> **Riferimenti:** `GEMINI.md` (Regole 8–10, 12), `docs/idee_e_promemoria.md` (`COM-04`, `COM-22`, `COM-26`, `COM-30`, `COM-36`, `MIG-02`).

---

## 1. Principi Inviolabili (Validi per Ogni Progetto)

1. **Zero dati aziendali nel codice:** sorgenti e dati vivono sempre in alberi separati.
2. **Isolamento totale `PROD` vs `DEV`:** porte, cartelle dati locali, backup, `vault_id`/`env` e cartelle Sync non devono mai sovrapporsi.
3. **Zero dati in chiaro fuori dal PC:** il DB SQLite live (`WAL`) non sta mai in Dropbox/OneDrive/Google Drive. Fuori dal PC escono solo file cifrati **End-to-End** con **`AAD`** autenticato e metadati tecnici minimi protetti da `HMAC`.
4. **Zero-Knowledge reale (`COM-36`):** il produttore non riceve, non salva e non può recuperare o decrittare in alcun modo la chiave/passphrase del cliente.
5. **Stato di allineamento univoco:** vietato basarsi su `mtime` di sistema o su ore locali; si usano contatori logici, genealogia e hash canonici (`revision`, `snapshot_id`, `parent_snapshot_id`, `db_content_hash`) con soli timestamp **UTC (`Z`)**.
6. **Trasporto e crittografia agnostici (riutilizzabili):** `sync_crypto` e `SyncTransport` non devono importare logica di dominio (`documenti`/`regole`), così da poter essere condivisi tra `Archivio_Documenti`, `Archivio_BackOffice` e `Rapportini`.

---

## 2. Schema Cartelle PC Standard (Windows — Multi-Progetto)

| Categoria | Percorso Standard | Regole |
| :--- | :--- | :--- |
| **Codice sorgente** | `C:\Sviluppo\<Progetto>\` | Solo codice, test, script, installer (`git`). Nessun dato cliente/DB. |
| **App installata** | `%LOCALAPPDATA%\<AppName>_App\` *(oppure `C:\Program Files\<AppName>\` in produzione)* | Gestita esclusivamente dall'installer Inno Setup (`.exe`) e da `unins000.exe`. Mai modificata a mano. |
| **Dati locali `PROD`** | `%LOCALAPPDATA%\<AppName>\` | DB SQLite live (`WAL`), `archivio_documenti/`, `logs/`, `queue_staging/`, chiavi DPAPI locali. |
| **Dati locali `DEV`** | `%LOCALAPPDATA%\<AppName>_DEV\` | Copia isolata per test e collaudi (porta dedicata es. `8766`). |
| **Backup locali** | `%LOCALAPPDATA%\<AppName>\backups\` | Backup automatici pre-migrazione, pre-sync export/import e `backups\corrotti\` in caso di errore integrità. |
| **Sync condiviso `PROD`** | `<Cloud_o_USB>\SyncApps\<AppName>\PROD\` | Solo `sync_vault.json`, `sync_manifest.json`, `sync_snapshot.enc`, `blobs\*.enc`, `history\`. |
| **Sync condiviso `DEV`** | `<Cloud_o_USB>\SyncApps\<AppName>\DEV\` | Identico ma rigorosamente separato da `PROD` (verificato crittograficamente tramite `env` in `AAD`). |

### Variabili d'ambiente standard (coerenti su tutti i progetti)
- `<APP>_DATA_DIR` — override radice dati locali (obbligatorio in `DEV` e nei test automatici).
- `<APP>_NETWORK_MODE` — `LOCAL_SINGLE` | `LOCAL_SYNC` | `LAN_SERVER` (predisposizione futura).
- `<APP>_PORT` — porta locale (es. `8765` `PROD`, `8766` `DEV`). *(Da aggiungere in `backend/config.py` per `Archivio_Documenti`: `ARCHIVIO_PORT`.)*
- `<APP>_ENV` — `PROD` | `DEV` (default `PROD`; derivabile con guardia se `data_root` termina in `_DEV` nei soli ambienti di sviluppo).

---

## 3. Architettura Crittografica Sync 2 PC (Zero-Knowledge, 2 Livelli `KEK → DEK`)

> **Dipendenza verificata:** `cryptography` (già installata in `.venv` alla versione `51.0.1`) include nativamente **`AESGCM`**, **`HKDF` (SHA-256)** e **`Argon2id`**. Zero nuove dipendenze esterne necessarie: va solo dichiarata **esplicitamente** in `requirements.txt` (non più lasciata transitiva).

### 3.1 Scelta del Cliente in Configurazione Iniziale (`1 → 2 → 3`)
Il cliente sceglie **un solo metodo** (niente scorciatoie deboli in parallelo):
1. **Recovery Key casuale a 256-bit (consigliata):**
   - Generata offline con `os.urandom(32)`.
   - Presentata in **Base32 leggibile a gruppi (`XXXX-XXXX-...`) con checksum integrato** (riduce drasticamente gli errori di trascrizione rispetto a 64 caratteri hex).
   - Possibilità di generare una scheda stampabile `.html`/`.txt` **solo in locale** (mai salvata nella cartella Sync).
2. **Passphrase lunga:**
   - Minimo **20 caratteri / 5 parole casuali**, derivata **una sola volta** allo sblocco/rotazione con **`Argon2id`** (parametri minimi OWASP: memoria ≥ `64 MiB` / `65536 KiB`, iterazioni ≥ `3`, parallelismo `1`).

**Vincoli *Poka-Yoke* obbligatori:**
- Verifica di conferma (ridigitazione/reinserimento con check del checksum/key_check) prima di cifrare il primo snapshot.
- Spunta esplicita obbligatoria (disattivata di default): *"Ho salvato la chiave al sicuro. Sono consapevole che il produttore non la conserva e non può in alcun modo aprire o recuperare i backup se la perdo."*
- Salvataggio **solo in locale** protetto da **Windows DPAPI** (mai esportata nella cartella Sync, mai inclusa nei log o nei pacchetti di assistenza).

### 3.2 Modello a 2 Livelli: `KEK → Vault Key (DEK)` (Performance & Rotazione)
Applicare `Argon2id` (64 MiB) a ogni singolo allegato bloccherebbe il PC con centinaia di PDF. La cifratura usa quindi **2 livelli**:

1. **KEK (Key Encrypting Key — 32 byte):**
   - Se `RECOVERY_KEY_256`: `KEK = HKDF-SHA256(recovery_key_bytes, salt=kdf_salt, info="ADPS1|kek|recovery")`.
   - Se `ARGON2ID_V1`: `KEK = Argon2id(passphrase_utf8, salt=kdf_salt, params=kdf_params)` (eseguito **una sola volta** allo sblocco o alla configurazione).
2. **Vault Key / DEK (32 byte casuali):**
   - Generata una sola volta alla creazione del vault (`os.urandom(32)`).
   - Salvata in `sync_vault.json` **unicamente cifrata** (`wrapped_vault_key`) con `AES-256-GCM` sotto chiave derivata `wrap_key = HKDF-SHA256(KEK, salt=wrap_salt_16B, info="ADPS1|wrap")` e `AAD` di tipo `vault_wrap` (vincolata a `kdf_context`).
   - **Vantaggio:** cambiare passphrase / passare da Recovery Key a Passphrase verifica prima `key_check`, salva un backup locale del vecchio `sync_vault.json` e ricifra solo i pochi byte di `wrapped_vault_key`, **senza ricifrare gigabyte di `blobs/*.enc`**.
3. **Sub-key derivate in microsecondi dalla `vault_key`:**
   - `file_key` per ogni file `.enc`: `HKDF-SHA256(vault_key, salt=file_salt_16B, info="ADPS1|file|" + kind)`.
   - `blob_id_key`: `HKDF-SHA256(vault_key, salt=b"", info="ADPS1|blob_id")`.
   - `manifest_mac_key`: `HKDF-SHA256(vault_key, salt=b"", info="ADPS1|manifest_mac")`.

### 3.3 File di Identità Vault (`sync_vault.json`)
Creato alla prima inizializzazione del vault, **zero dati aziendali**:
- `vault_format_version`: `1`
- `app_id`: es. `"archivio_documenti_pro"`
- `env`: `"PROD"` | `"DEV"` *(impedisce incroci accidentali tra test e produzione)*
- `vault_id`: UUID v4 casuale
- `kdf_mode`: `"RECOVERY_KEY_256"` | `"ARGON2ID_V1"`
- `kdf_salt_b64`: 16 byte casuali Base64
- `kdf_params`: `{ "memory_kib": 65536, "iterations": 3, "lanes": 1 }` (solo per `ARGON2ID_V1`)
- `wrapped_vault_key`: file binario Base64 cifrato con `KEK` + `AAD(kind="vault_wrap", object_id=vault_id)`
- `key_check`: token sentinella cifrato con `vault_key` + `AAD(kind="key_check", object_id=vault_id)` — **consente al PC 2 di verificare in `< 0,1s` chiave corretta, `vault_id` ed `env` prima di qualsiasi download pesante.**
- `created_at_utc`: ISO-8601 UTC `Z`

### 3.4 Formato Binario Cifrato Versionato (con Magic & `AAD` Obbligatorio)
Ogni file `.enc` (snapshot DB, history e allegati `blobs/<blob_id>.enc`) usa il formato:

```text
[ 4B Magic "ADPS" ] || [ 1B FormatVer (0x01) ] || [ 16B FileSalt ] || [ 12B Nonce ] || [ Ciphertext + 16B GCM Tag ]
```

- **Algoritmo:** `AES-256-GCM` con `Nonce = os.urandom(12)` sempre nuovo per ogni operazione e `FileSalt = os.urandom(16)` sempre nuovo.
- **`AAD` obbligatorio (autenticato dal GCM Tag):**
  ```text
  ADPS1|<app_id>|<env>|<vault_id>|<kind>|<object_id>[|<kdf_context>]
  ```
  dove `kind` ∈ `{vault_wrap, key_check, snapshot, blob, history}` e `object_id` è rispettivamente `vault_id`, `vault_id`, `snapshot_id`, `blob_id` o `snapshot_id`. Per `vault_wrap` e `key_check` si aggiunge il suffisso `|<kdf_context>` (`RECOVERY_KEY_256` oppure `ARGON2ID_V1:<memory_kib>:<iterations>:<lanes>`) come difesa anti-downgrade dei parametri KDF. *(Nota implementativa: i file in `history/` usano nome ordinabile `r######_<snapshot_id>.enc` e sono cifrati con `kind="snapshot"` e `object_id=<snapshot_id>`; `kind="history"` è riservato.)*
- **Effetto di sicurezza:** impedisce swap tra due file `.enc`, riuso di vecchi blob/snapshot sotto altro nome, e incrocio tra vault diversi o tra `PROD` e `DEV`.

### 3.5 Allegati Opachi (`blobs/<blob_id>.enc`) — Zero Leak di Presenza
- Nominare i blob `sha256(plaintext).enc` permetterebbe a chi già possiede una fattura nota di verificarne la presenza nell'archivio.
- Si usa invece:
  ```text
  blob_id = HMAC-SHA256(blob_id_key, sha256_bytes(plaintext)).hex()
  ```
- **Vantaggi:** deduplica esatta dentro lo stesso vault, zero nomi file aziendali esposti e zero conferma di presenza verso l'esterno.
- **Integrità end-to-end:** l'elenco `(rel_path, plaintext_sha256, blob_id, size_bytes)` vive **dentro il DB cifrato**. Dopo la decrittazione di ogni blob si verifica sempre il `plaintext_sha256` reale.

### 3.6 Manifest Minimale Autenticato (`sync_manifest.json`) & Anti-Rollback
Contiene **solo metadati tecnici** (zero ragioni sociali, P.IVA, importi o nomi file), più autenticazione `HMAC`:
- `manifest_version`: `1`
- `app_id`, `app_version`, `schema_version`, `env`, `vault_id`
- `device_id` (UUID locale non sincronizzato)
- `snapshot_id` (UUID univoco dello snapshot)
- `parent_snapshot_id` (UUID dello snapshot da cui deriva; `null` sul primo export)
- `revision` (intero monotono incrementale `#1, #2, ...`)
- `created_at_utc` (ISO-8601 UTC `Z`)
- `snapshot_sha256` (SHA-256 del file cifrato `sync_snapshot.enc`)
- `db_content_hash` (SHA-256 canonico del solo contenuto aziendale sincronizzato)
- `blobs_count`
- **`manifest_mac`:** `HMAC-SHA256(manifest_mac_key, canonical_json_without_mac)` — impedisce alterazioni esterne di `revision`, `parent_snapshot_id`, `schema_version` o `snapshot_sha256`.

**Doppia difesa anti-rollback:** `sync_snapshot.enc` contiene al proprio interno una copia di `(vault_id, env, snapshot_id, parent_snapshot_id, revision, db_content_hash, created_at_utc)` (tabella/record `sync_meta`). In import si verifica che:
1. `manifest_mac` sia valido;
2. `snapshot_sha256` coincida con il file cifrato;
3. `AAD` combaci con `env`, `vault_id` e `snapshot_id` del manifest;
4. il `sync_meta` decrittato coincida campo-per-campo col manifest;
5. il `revision` remoto non sia inspiegabilmente inferiore all'ultimo `revision` già accettato dal PC (salvo rollback esplicito confermato dall'utente da `history/`).

### 3.7 Definizione Esplicita di `db_content_hash` (Zero Falsi Conflitti)
Per evitare falsi `DA INVIARE` / `CONFLITTO` causati da operazioni locali (apertura app, log diagnostici, coda job transitoria):
- `db_content_hash` va calcolato in **un unico punto** (`backend/storage/sync/state.py`) su una **allowlist esplicita** di sole tabelle e colonne aziendali sincronizzate (escludendo `LOCAL_ONLY_SETTING_KEYS`, `logs`, `job_queue`, `sqlite_sequence`, `last_sync_*`, `device_id`, `sync_folder`, `sync_state_*` locali).
- Serializzazione canonica deterministica: righe ordinate per chiave stabile (preferibilmente `record_uuid` / chiave primaria logica), JSON UTF-8 `sort_keys=True, separators=(",", ":")`, `NULL`/numeri/stringhe normalizzati in modo identico.
- **Test automatico obbligatorio:** aprire l'app, leggere documenti o scrivere righe in `logs` **non** deve cambiare `db_content_hash`.

---

## 4. Interfaccia `SyncTransport` (Trasporto Agnostico)

```text
SyncTransport (interfaccia astratta)
├── read_vault() -> Optional[dict]
├── write_vault(vault: dict) -> None
├── read_manifest() -> Optional[dict]
├── write_manifest(manifest: dict) -> None
├── read_snapshot(dest_path: Path) -> None
├── write_snapshot(src_path: Path) -> None
├── list_blobs() -> set[str]
├── read_blob(blob_id: str, dest_path: Path) -> None
├── write_blob(blob_id: str, src_path: Path) -> None
├── delete_blob(blob_id: str) -> None
├── list_history() -> list[str]
├── archive_snapshot_history(snapshot_id: str, src_path: Path) -> None
└── prune_history(keep: int) -> list[str]
```

Driver previsti:
1. **`FolderTransport` (subito):** Dropbox, OneDrive, Google Drive, cartella di rete o chiavetta USB.
   - **Scrittura atomica obbligatoria:** file temporaneo univoco `<nome>.<device_id>.<uuid>.tmp` nella stessa cartella → `flush()` + `os.fsync()` → `os.replace()` con retry ed *exponential backoff* su `PermissionError`/file lock temporanei.
   - **Ordine di scrittura in export:** (1) nuovi `blobs/*.enc` → (2) `sync_snapshot.enc` → (3) copia in `history/` → (4) `sync_manifest.json` **sempre per ultimo** (così l'altro PC non vede mai un manifest che punta a file non ancora caricati).
2. **`ManualBundleTransport` (opzionale successivo):** pacchetto unico `.adp-sync` cifrato per scambio manuale via USB/email.
3. **`LanServerTransport` (predisposizione futura):** agganciato a `NETWORK_MODE=LAN_SERVER`, non implementato ora.

---

## 5. Stato di Allineamento Univoco (Zero Falsi Conflitti)

Confronto basato esclusivamente su `snapshot_id`, `parent_snapshot_id`, `revision`, `db_content_hash` e verifica `HMAC`/`AAD` (zero `mtime`):

| Stato UI | Condizione | Comportamento |
| :--- | :--- | :--- |
| `🟢 ALLINEATO` | `local_id == remote_id` oppure `local_content_hash == remote_content_hash` | Nessuna azione richiesta. |
| `🔵 DA INVIARE` | `remote_id == local_parent_id` (o remoto vuoto) | Un clic su **Invia modifiche**. |
| `🟡 AGGIORNAMENTO DISPONIBILE` | `local_id == remote_parent_id` | Un clic su **Ricevi aggiornamenti**. |
| `🔴 CONFLITTO REALE` | Entrambi modificati rispetto allo stesso antenato | **Blocco automatico**; richiesta decisione esplicita con backup preventivo obbligatorio. |
| `⛔ INCOMPATIBILE / NON VALIDO` | `schema_version` remoto > locale, `env` errato (`PROD`↔`DEV`), `manifest_mac`/checksum/`AAD` falliti, chiave errata o file ancora in trasferimento | Blocco import/export e spiegazione chiara in italiano. |

---

## 6. Recupero Sicuro, Garbage Collection Blob, Refactor & Migrazione

- **Staging obbligatorio & sanificazione:** ogni export include solo `impostazioni` in allowlist (`SYNC_ALLOWED_COMPANY_SETTINGS`) ed esclude sempre `logs` e `job_queue` (preservati localmente durante ogni import). Ogni import decritta DB e blob (con limiti `st_size` pre-copia) in una cartella temporanea dentro `backups/`, verifica `plaintext_sha256`, verifica `sync_meta` anti-rollback, esegue eventuali migrazioni e `PRAGMA integrity_check` **prima** di sostituire il DB attivo e i file in `archivio_documenti/` (con backup/rollback dei file live sovrascritti).
- **Rotazione storica (`history/`):** conserva gli ultimi `N` snapshot cifrati (default `10`) nominati `r######_<snapshot_id>.enc` (ordinati per revisione, immuni dal `mtime` cloud) per rollback controllato.
- **Garbage Collection (GC) sicura dei `blobs/`:** un blob remoto orfano è cancellabile **solo** sotto `SYNC_OP_LOCK`, con `manifest` e `sync_snapshot.enc` entrambi presenti e coerenti, se non referenziato né da `sync_snapshot.enc` né da alcuno degli snapshot conservati in `history/`, tramite comando esplicito con **`--dry-run` di default** e conferma esplicita (`confirm_delete=True`, età minima ≥ `3600s` via API).
- **Backup locale pre-operazione:** automatico prima di ogni export, import, cambio passphrase o migrazione schema.
- **Refactor modulare (`backend/storage/sync/`):** implementato su `feat/sync-cifrato` suddividendo il trasporto/sync cifrato in moduli piccoli (`crypto.py`, `crypto_vault.py`, `transport.py`, `bundle.py`, `state.py`, `state_hash.py`, `manager.py`, `manager_helpers.py`, `manager_import.py`, `manager_maintenance.py`), mantenendo `backend/storage/sync_manager.py` come compatibilità legacy durante la transizione.
- **Migrazione controllata dal vecchio Sync in chiaro:**
  - I vecchi snapshot in chiaro (`DB_CONDIVISO_ARCHIVIO_DOCUMENTI\{PRODUZIONE, TEST_DEV}`) restano **sola lettura / backup** durante la transizione.
  - Tool/procedura di migrazione una-tantum con **`--dry-run` di default** per popolare i nuovi vault cifrati `SyncApps\ArchivioDocumentiPro\{PROD, DEV}` (collaudo prima su `DEV`, solo dopo su `PROD`).
  - Alla dismissione definitiva dei vecchi file in chiaro su Dropbox, tenere conto della **retention di 366 giorni di Dropbox Business** (eventuale eliminazione definitiva lato admin cloud se richiesta per privacy).
- **Mini-cruscotto UI:**
  - Badge persistente in sidebar con uno dei 5 stati + data/ora ultimo sync riuscito.
  - Controllo automatico in lettura all'avvio dell'app.
  - Avviso discreto alla chiusura se lo stato è `🔵 DA INVIARE`.
  - Pulsanti 1-clic: **`Invia modifiche`** e **`Ricevi aggiornamenti`** (plus wizard iniziale `1 → 2 → 3` per scelta Recovery Key vs Passphrase e verifica `key_check`).

---

## 7. Checklist di Verifica Prima dell'Attivazione su `PROD`
1. `cryptography` dichiarata esplicitamente in `requirements.txt` + `pip-audit` e test automatici (`pytest`) verdi su: round-trip `RECOVERY_KEY_256` e `ARGON2ID_V1`, rifiuto chiave errata, rifiuto `AAD`/swap blob, rifiuto `env` errato (`PROD`↔`DEV`), rifiuto `manifest_mac` alterato, rifiuto rollback `revision`, invarianza `db_content_hash` su `logs`/lettura, retry scrittura atomica `.tmp` univoci.
2. Verifica completa su `DEV` (`8766` ↔ `SyncApps\ArchivioDocumentiPro\DEV`) tra **2 PC reali** (`PC Casa` ↔ `PC Ufficio`), incluso cambio passphrase senza ricifrare i `blobs/` e simulazione `CONFLITTO REALE`.
3. Solo a test `DEV` 100% verdi: passaggio controllato di `PROD` (`8765` ↔ `SyncApps\ArchivioDocumentiPro\PROD`) con backup completo pre-migrazione.
