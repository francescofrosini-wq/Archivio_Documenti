# Ricevuta di Revisione — Fix Tecnici Audit Sicurezza (punti 1–5, 7, 11, deadlock Sync e P7M binario)

- **Data/ora:** 2027-01-01 22:10 (PC `CASA`)
- **Revisore:** chat separata con `RUOLO REVISORE` — modello **`Gemini Helium (XHigh)`** (soglia minima `XHigh` soddisfatta)
- **Branch / base:** `feat/sync-cifrato` (modifiche in working tree su commit `64d1808`, `APP_VERSION = 0.1.5`, `SCHEMA_VERSION = 6`)
- **Sostituisce:** [ricevuta_audit_sicurezza_conformita_2027-01-01.md](ricevuta_audit_sicurezza_conformita_2027-01-01.md) (marcata `SOSPESA`)
- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA** *(superata il 2027-01-02 da `ricevuta_riallineamento_impronte_2027-01-02.md`: solo riallineamento impronte al formato LF, contenuto dei file invariato; esito originario: lotto fix tecnici 1–5, 7, 11 + deadlock Sync + `.p7m` binario · 🔴 **ROSSO** commercializzazione pubblica `v1.0.0`, in attesa punti documentali/legali 14–19 e firma Authenticode)*

---

## 1. Controlli eseguiti al momento
| Controllo | Esito |
| :--- | :--- |
| `pytest tests/accettazione/test_accettazione_sicurezza_audit.py -q` | `9 passed in 2.15s` — **`VERIFICATO`** |
| `pytest -q` (suite completa) | `454 passed, 1 skipped, 1 warning`, `1 failed` (`test_git_rispetta_esito_pre_commit`: errore MSYS sandbox `sh.exe: 0xC0000022`) — **`VERIFICATO`** (suite) / **`NON VERIFICABILE DA QUI`** (singolo test MSYS in sandbox) |
| `ruff check .` | `All checks passed!` — **`VERIFICATO`** |
| `dev/check_ambiente.py --controllo-segreti` | OK (nessun segreto o dato aziendale rilevato) — **`VERIFICATO`** |
| `dev/check_frontend_js.py` | `18/18 file superati (0 errori)` — **`VERIFICATO`** |
| `dev/verifica_moduli.py` | `0 errori, 1 avviso` (4 file non ancora assegnati a modulo in `dev/moduli_manifest.json`) — **`VERIFICATO`** |
| Prova `.p7m` binario con byte finale `0x0A` | `BINARY_P7M_0A_OK` (`_maybe_decode_base64_p7m` non tronca più DER binari) — **`VERIFICATO`** |
| Verifica completezza `requirements.lock.txt` | Tutte le dipendenze dirette e transitive Python 3.14 Windows coperte da `--hash=sha256` (0 mancanti) — **`VERIFICATO`** |
| `pip-audit` live / verifica hash online PyPI | Nessuna rete in sandbox — **`NON VERIFICABILE DA QUI`** |
| Verifica manuale UI browser con nuova `SHELL_CSP_HEADER` | Da confermare visivamente su Edge/Chrome (PDF.js e font) — **`NON VERIFICABILE DA QUI`** |

---

## 2. Esito per criteri verificati
- **`VERIFICATO`:**
  - **Punto 1 (`.p7m`):** `fatturapa_preview.py:219` mostra ora `"Busta P7M letta (firma digitale NON verificata)"`.
  - **Punti 2 e 11 (Header HTTP):** `backend/server.py` invia `SHELL_CSP_HEADER` (`default-src 'self'`, `script-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`; `/api/documents/{doc_id}/pdf` invia `X-Content-Type-Options: nosniff` restando incorporabile nell'iframe interno.
  - **Punto 3 + anti-deadlock (`POST /api/sync-enc/folder` e `/init`):** `_acquire_sync_locks()` blocca con `409` se `SYNC_OP_LOCK` o `_UNLOCK_LOCK` sono occupati; `get_sync_enc_summary()` viene chiamato solo **dopo** il rilascio dei lock nel blocco `finally` (deadlock risolto e coperto da `test_punto3b`).
  - **Punto 4 (`defusedxml`):** `fatturapa_parser.py` e `fatturapa_preview.py` usano `defusedxml.ElementTree` con gestione `DefusedXmlException`; `defusedxml` esplicitato in `requirements.txt` e presente con hash in `requirements.lock.txt`; `DOCTYPE`/`ENTITY` bloccati sia in UTF-8 sia in UTF-16.
  - **Punto 5 (`unprotect_secret`):** comportamento *fail-closed* (`return ""` su prefisso assente/sconosciuto o base64 corrotto).
  - **Punto 7 (Installer & lockfile):** `installer/setup_venv.bat` (`69 CRLF, 0 bare LF`) installa con `--require-hashes --no-deps -r requirements.lock.txt`; `installer/build_installer.ps1` copia `requirements.lock.txt` nello staging.
  - **Fix extra `.p7m` binario:** `_maybe_decode_base64_p7m()` ritorna `raw_bytes` senza `.strip()` quando il primo byte è `0x30`.
- **`NON VERIFICABILE DA QUI`:** CVE online (`pip-audit`), verifica hash online PyPI, test hook MSYS `test_git_rispetta_esito_pre_commit` in sandbox e prova visiva browser con nuova CSP.

---

## 3. Limiti residui dichiarati (aperti per i lotti successivi)
- **Punto 6:** `backend/api/security.py` invariato — mutazioni locali senza `Origin` e `Sec-Fetch-Site` non richiedono ancora `X-Local-Token` (scelta da documentare/confermare con l'utente per compatibilità CLI/test).
- **Punti 8–13 (bassa gravità/manutenibilità):** picco RAM snapshot grandi, verifica symlink uniforme in `file_archive.py`, hash pre-migrazione su schemi vecchi, validazioni minori `app_id`/`db_content_hash`, 35 file sopra 400 righe, piccoli disallineamenti docs/UI (`guida_ufficio.md`, `index.html`, `archivio_setup.iss`, 4 file fuori `moduli_manifest.json`).
- **Punti 14–19 (commercializzazione `v1.0.0`):** `SECURITY.md`, SBOM/VEX, informativa GDPR/DPA Gemini, disclaimer AI Act e CAD/fiscale, `LICENSE`/EULA B2B, `THIRD_PARTY_NOTICES.md` (`Apache-2.0`, `MIT`, `BSD`, `MPL-2.0`) e firma Authenticode sull'installer `.exe`.

---

## 4. Impronte dei file revisionati (SHA-256, primi 16 caratteri)
```text
0eaa174c4d49c80c  backend/api/documents_routes.py
11d1ffccf15733a9  backend/api/sync_routes.py
56c219694c440474  backend/ingestion/fatturapa_parser.py
7af44cae5337987c  backend/ingestion/fatturapa_preview.py
48f81a9ce9e2bda9  backend/server.py
46ca7fab4b2e2ccf  backend/storage/secrets_dpapi.py
2c530b1fa7cf261d  installer/build_installer.ps1
8e31390371e70c74  installer/setup_venv.bat
817881d8fcafb678  requirements.txt
d76884d5c301bb4e  requirements.lock.txt
1159b252e61efbf2  tests/accettazione/test_accettazione_sicurezza_audit.py
```
Se una di queste impronte cambia prima del commit o merge, questa ricevuta non vale più e va marcata `SOSPESA`.

---

## 5. Via libera
- **Commit del lotto tecnico su `feat/sync-cifrato`:** **VIA LIBERA** (consigliato eseguire prima fuori sandbox `test_git_rispetta_esito_pre_commit` e `pip-audit`, oltre a un rapido giro visivo su browser per PDF.js/font sotto la nuova CSP).
- **Commercializzazione pubblica (`v1.0.0`):** resta **BLOCCATA** in attesa dei punti `14–19`, firma Authenticode e revisione legale umana.
- **Modello consigliato per il passo successivo:** **`Gemini Helium (High)`** per `SECURITY.md`, `THIRD_PARTY_NOTICES.md`, SBOM e pulizia disallineamenti minori; **`XHigh`** se si tocca di nuovo sicurezza/crittografia/Sync/`security.py`.
