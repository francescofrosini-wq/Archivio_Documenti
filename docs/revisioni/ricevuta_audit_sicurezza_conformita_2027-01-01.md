# Ricevuta di Revisione — Audit Sicurezza, Crittografia, Regola d'Arte e Conformità UE/IT

- **Data/ora:** 2027-01-01 21:54 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — prima passata panoramica `Gemini Helium (High)`, audit approfondito sicurezza/crittografia rieseguito con **`Gemini Helium (XHigh)`** (soglia minima `XHigh` soddisfatta)
- **Branch / base:** `feat/sync-cifrato` (su commit `64d1808`, `APP_VERSION = 0.1.5`, `SCHEMA_VERSION = 6`)
- **Esito:** **`SOSPESA`** *(superata dalla ricevuta di verifica fix [ricevuta_fix_sicurezza_audit_2027-01-01.md](ricevuta_fix_sicurezza_audit_2027-01-01.md) dopo modifica dei file revisionati; esito originario: 🟡 **CON RISERVE** uso interno / Beta privata · 🔴 **ROSSO** commercializzazione)*

> **Avvertenza legale:** questa ricevuta è un controllo **tecnico-documentale** su codice, configurazioni e documenti del repository. Non costituisce parere legale né sostituisce un avvocato IT/privacy, un DPO o un commercialista per la conformità normativa finale (GDPR, CRA, AI Act, Direttiva Responsabilità Prodotto, CAD/fiscale, marchi).

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest -q` (suite completa) | `445 passed, 1 skipped, 1 warning, 1 failed` — **`NON VERIFICABILE DA QUI`** il singolo test `tests/accettazione/test_accettazione_c1_controllo_commit.py::test_git_rispetta_esito_pre_commit` (errore MSYS sandbox `sh.exe: 0xC0000022`) |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | Nessun segreto o dato aziendale rilevato nel repository — **`VERIFICATO`** |
| `dev/check_frontend_js.py` | `18/18 file superati (0 errori)` — **`VERIFICATO`** |
| `dev/verifica_moduli.py` | `0 errori, 1 avviso` (4 file non assegnati a modulo in `dev/moduli_manifest.json`: `fatturapa_parser.py`, `fatturapa_preview.py`, `zip_extractor.py`, `draft_store.js`) — **`VERIFICATO`** |
| Dipendenze & licenze in `.venv` | Nessuna libreria `GPL`/`AGPL` rilevata (`MIT`, `BSD-2/3-Clause`, `Apache-2.0`, `PSF`, `MIT-CMU`, più `MPL-2.0` per `certifi`); `frontend/vendor/pdfjs/LICENSE` (`Apache-2.0`) presente — **`VERIFICATO`** |
| `pip-audit` live online (database CVE) | Nessun accesso di rete in sandbox — **`NON VERIFICABILE DA QUI`** |
| Verifica su disco moduli critici (`XHigh`) | Letti integralmente i file elencati in sezione 4 — **`VERIFICATO`** |

---

## 2. Esito per criteri tecnici e normativi

### A. **`VERIFICATO`** (già a regola d'arte)
- **Separazione codice/dati e integrità DB:** DB SQLite `WAL` con `PRAGMA foreign_keys = ON`, `busy_timeout = 10000`, backup atomici con `PRAGMA integrity_check` e dati fuori dal repo (`backend/config.py`, `backend/storage/database.py`, `backend/storage/migrations/runner.py`).
- **Nucleo crittografico Sync Zero-Knowledge (`backend/storage/sync/crypto.py`, `crypto_vault.py`, `transport.py`, `bundle.py`, `state.py`, `state_hash.py`):**
  - `AES-256-GCM` con nonce casuale 96-bit, `file_salt` 128-bit unico per file, chiave per-file via `HKDF-SHA256`, `AAD` vincolante su `app_id`, `env`, `vault_id`, `kind`, `object_id` e `kdf_context`.
  - `Argon2id` con minimi `64 MiB / 3 iterazioni / 1 lane` e tetti anti-DoS (`256 MiB / 10 / 4`).
  - Recovery Key 256-bit (56 caratteri Base32) con checksum 24-bit e confronto in tempo costante (`hmac.compare_digest`).
  - `blob_id` opaco (`HMAC-SHA256`), `manifest_mac` verificato prima delle operazioni, `rewrap_vault_key` verificato contro `key_check`, protezione anti-rollback su revisione, anti-incrocio `PROD`/`DEV`, rollback atomico dei file in staging e sanificazione DB (`PRAGMA secure_delete = ON` + `VACUUM`).
- **Protezioni di base su ingestion, Excel e anteprima FatturaPA:**
  - `zip_extractor.py`: blocchi anti-zip-bomb (rapporto compressione e byte reali in streaming), anti-path-traversal, anti-symlink, rifiuto zip annidati e protetti da password.
  - `documents_routes.py`: `_excel_safe_text()` contro Formula Injection; `api_document_preview()` invia `PREVIEW_CSP_HEADER` restrittivo (`default-src 'none'`), `X-Content-Type-Options: nosniff` ed escape HTML.
  - `security.py` + `server.py`: validazione header `Host` anti-DNS rebinding, verifica `Origin` e `Sec-Fetch-Site`.
  - `requirements.lock.txt`: impronte SHA-256 PyPI presenti.

### B. **`NON VERIFICATO`** (rilievi da correggere)

#### 🔴 Alta gravità (1)
1. **Dicitura fuorviante sulla firma digitale `.p7m`:** `backend/ingestion/fatturapa_preview.py:220` mostra il bollino verde `"Firma P7M verificata strutturalmente"`, ma `extract_xml_from_p7m()` in `backend/ingestion/fatturapa_parser.py:148-202` **non verifica** la firma crittografica CAdES/CMS, né il digest né il certificato del firmatario (salta `version` e `digestAlgorithms` per estrarre l'XML).
   - **Azione richiesta:** sostituire la dicitura con *"Busta P7M letta (firma digitale NON verificata)"* oppure implementare verifica crittografica CAdES completa con controllo validità certificato.

#### 🟠 Media gravità (6)
2. **Header di sicurezza HTTP assenti sulla shell principale:** `backend/server.py` non imposta `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options` / `frame-ancestors 'none'` né `Referrer-Policy: no-referrer` (presenti solo su `/documents/{doc_id}/preview`).
3. **Race condition su `POST /folder` durante Sync in corso:** `backend/api/sync_routes.py:136-144` non acquisisce `SYNC_OP_LOCK` né `_UNLOCK_LOCK`. Un cambio cartella durante `export`, `import` o `history/restore` consente il completamento del vecchio thread con sovrascrittura di `save_local_sync_state()` sopra la configurazione della nuova cartella.
   - **Azione richiesta:** restituire `409 Conflict` se `SYNC_OP_LOCK` o `_UNLOCK_LOCK` sono occupati.
4. **Parser XML con regex manuale anziché `defusedxml`:** `backend/ingestion/fatturapa_parser.py:338` e `backend/ingestion/fatturapa_preview.py:125` usano `xml.etree.ElementTree` con filtro regex `<!DOCTYPE|ENTITY` (e la pre-verifica in `fatturapa_preview.py:121` ispeziona solo i primi 4096 byte prima di `_decode_xml_bytes`). Sostituire con `defusedxml.ElementTree` (già installato in `.venv`, da esplicitare in `requirements.txt`).
5. **Helper `unprotect_secret()` fail-open e fallback `b64:` non-Windows:** in `backend/storage/secrets_dpapi.py:117` `unprotect_secret()` restituisce la stringa in chiaro se manca prefisso `dpapi:`/`b64:` (i chiamanti ufficiali filtrano già col prefisso, ma l'helper va chiuso fail-closed). Su sistemi non-Windows `b64:` non è cifratura.
6. **Mutazioni senza `X-Local-Token` in assenza di `Origin`/`Sec-Fetch-Site`:** `backend/api/security.py:106-115` consente chiamate locali non-browser senza token anche sugli endpoint sensibili/distruttivi (`/api/sync-enc/*`, impostazioni, documenti). Va documentato o blindato prima della distribuzione commerciale.
7. **Installer non vincolato al lockfile con hash:** `installer/setup_venv.bat:42` esegue `pip install -r requirements.txt` (versioni mobili `>=`) invece di `requirements.lock.txt --require-hashes`.

#### 🟡 Bassa gravità, manutenibilità e disallineamenti (6)
8. **Picco RAM su snapshot cifrati grandi:** `crypto.py`, `manager.py` e `manager_import.py` leggono interi file `.enc` e payload in RAM (`read_bytes()`, fino a `300 MiB` di snapshot), con possibili picchi ~`0,9–1 GB` su PC d'ufficio modesti.
9. **Verifica symlink/junction non uniforme:** `backend/storage/file_archive.py:122-150` (`resolve_archived_path`) garantisce `is_relative_to(archive_root)` ma non blocca symlink/junction come `manager_helpers.py:55-71`.
10. **Verifica hash pre-migrazione saltata su schemi precedenti:** `manager_import.py:153` ricalcola `db_content_hash` solo se `schema_version == SCHEMA_VERSION`.
11. **Difesa in profondità minore:** `create_vault()` (`crypto_vault.py:36`) non valida lunghezza/`|` di `app_id` (controllato poi in `build_aad`); `_validate_manifest_basics()` (`manager_helpers.py:144`) non verifica formato `hex64` di `db_content_hash`; `/documents/{doc_id}/pdf` (`documents_routes.py:228-241`) non invia `X-Content-Type-Options: nosniff`.
12. **Debito file grandi (manutenibilità):** 35 file superano le 400 righe in `tests/file_size_baseline.json` (i maggiori: `upload_routes.py` 1.470 righe, `document_detail_view.js` 1.322, `database.py` 965, `documents_routes.py` 925).
13. **Disallineamenti minori UI/docs/manifest:** `docs/guida_ufficio.md:8` cita ancora `Installa_ArchivioDocumentiPro_vX.Y.Z.cmd` invece di `.exe`; `frontend/index.html:25` mostra `v0.1.2` come placeholder iniziale; `installer/archivio_setup.iss:6` ha fallback `0.1.3`; 4 nuovi file mancano in `dev/moduli_manifest.json`.

#### 🔴 Mancanze per commercializzazione e conformità UE / Italia
14. **Cyber Resilience Act (Reg. UE 2024/2847):** assenti `SECURITY.md` (policy/canale di *coordinated vulnerability disclosure*), **SBOM** versionato (es. CycloneDX), registro **VEX** delle CVE e dichiarazione del periodo di supporto sicurezza. *(Nota: obblighi di notifica vulnerabilità/incidenti attivi da settembre 2026; piena applicazione/CE entro dicembre 2027.)*
15. **GDPR (Reg. UE 2016/679) & Codice Privacy (D.Lgs. 196/2003):** l'avviso in `frontend/js/views/settings_view.js:195` (2 righe) non sostituisce un'informativa privacy completa (Art. 13–14), le indicazioni sul DPA / trasferimenti extra-UE verso Google Gemini API (Art. 28 e 44–49) e sulla conservazione locale/Sync cloud.
16. **AI Act (Reg. UE 2024/1689):** chiarire esplicitamente in EULA e UI che l'estrazione AI è di supporto e richiede verifica umana prima dell'uso contabile/fiscale.
17. **CAD (D.Lgs. 82/2005) & normativa fiscale:** esplicitare che il software è un archivio operativo di supporto, **non** conservazione digitale a norma né validatore legale di firme FatturaPA `.p7m`.
18. **Contratti, licenze, Responsabilità Prodotto (Dir. UE 2024/2853) e OSS:** assenti `LICENSE` / **EULA B2B**, termini di aggiornamento/assistenza/limitazione responsabilità, policy di recesso (se mai venduto a ditte individuali/consumatori) e **`THIRD_PARTY_NOTICES.md` / `NOTICE`** con attribuzioni `Apache-2.0` (`PDF.js`, `google-genai`, `cryptography`, `requests`, ecc.), `BSD`, `MIT` e **`MPL-2.0`** (`certifi`). `installer/archivio_setup.iss` non include `LicenseFile` né `InfoBeforeFile`.
19. **Firma digitale installer Windows (Authenticode):** `installer/build_installer.ps1` non firma l'eseguibile `.exe` con `SignTool` (indispensabile per evitare blocchi SmartScreen e garantire integrità di distribuzione).

### C. **`NON VERIFICABILE DA QUI`**
- Scansione CVE live online (`pip-audit`) per assenza di rete nella sandbox.
- Esecuzione reale del test hook Git MSYS `test_git_rispetta_esito_pre_commit` in sandbox (`0xC0000022`).
- Disponibilità legale del marchio commerciale *"Archivio Documenti Pro"* in Italia/UE e conformità contrattuale/fiscale definitiva (serve legale umano/commercialista).

---

## 3. Limiti residui dichiarati (da inserire nel Threat Model)
- **Replay al primo collegamento / dopo reset locale:** senza un server centrale con contatore monotono, chi controlla la cartella cloud (senza chiave) potrebbe ripresentare uno snapshot storico autenticato quando `last_revision == 0`.
- **Memoria Python & scope DPAPI Windows:** in Python `vault_key` (`bytes`) non è azzerabile fisicamente in RAM; `CryptProtectData` usa `pOptionalEntropy=None` (altri processi dello stesso utente Windows possono decifrare).
- **Pubblicazione multi-file non atomica su cloud:** la scrittura di `sync_snapshot.enc` e `sync_manifest.json` su cartelle Dropbox/OneDrive/Google Drive non è transazionale tra 2 PC simultanei (mitigata da checksum, backup preventivo e stato `CONFLITTO_REALE`).

---

## 4. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
65f9e6bbc6a9d56f  backend/storage/sync/crypto.py
1df7cee4e870fbd6  backend/storage/sync/crypto_vault.py
5f0ebf96538d2aed  backend/storage/sync/transport.py
2243b26bf4724e4f  backend/storage/sync/bundle.py
d6f5a1949bd9a70d  backend/storage/sync/state.py
fc59f6a8f09aba1b  backend/storage/sync/state_hash.py
811f4974952ef211  backend/storage/sync/manager.py
c6e592ebf240778c  backend/storage/sync/manager_helpers.py
04de8f82a9b9ada6  backend/storage/sync/manager_import.py
da7e57ba7382c593  backend/storage/sync/manager_maintenance.py
4c106772870bf38c  backend/api/sync_session.py
289c0090962130b3  backend/api/sync_routes.py
0c8990272e6dab4d  backend/storage/secrets_dpapi.py
407fabccaa3a3f5c  backend/api/security.py
cd9e8aec252434c3  backend/api/documents_routes.py
16b1e0cc29a906f3  backend/server.py
fbaa4fd40c156399  backend/storage/file_archive.py
8bb5d647b26d8c5c  backend/ingestion/fatturapa_parser.py
8e182f00e6f7480c  backend/ingestion/fatturapa_preview.py
225af02bb88e248e  backend/ingestion/zip_extractor.py
a6d0437a042811f4  installer/archivio_setup.iss
239868be45110a44  installer/build_installer.ps1
f11d8f44ab21e44c  installer/setup_venv.bat
53357317b433f50e  frontend/index.html
90ddc79fa9d76119  docs/guida_ufficio.md
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

---

## 5. Via libera
- **Uso interno / Beta privata:** **ammissibile con riserve** dopo correzione del punto **1** (dicitura `.p7m`) e **3** (lock su `POST /folder`), più verifica esterna di `pip-audit` e del test hook MSYS fuori sandbox.
- **Commercializzazione pubblica (`v1.0.0`):** **BLOCCATA** finché non sono chiusi i punti **1–7** (sicurezza/installer), **14–19** (CRA, GDPR, AI Act, CAD, EULA, `THIRD_PARTY_NOTICES`, firma Authenticode) e la revisione legale umana.
- **Modello consigliato per il passo successivo:** **`XHigh`** per ri-verifica dei fix sicurezza/crittografia (punti 1–7); **`Medium`/`High`** per documentazione, `THIRD_PARTY_NOTICES`, `SECURITY.md` e disallineamenti minori (punti 12–13).
