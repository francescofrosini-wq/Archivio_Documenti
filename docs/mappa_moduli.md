# Mappa Moduli, Dipendenze, Compatibilità & Salute — Archivio Documenti Pro

> **Aggiornato il:** `2026-12-30 15:52` · **App:** `v0.1.4` · **Schema DB:** `v6` · **Stadio attivo:** `v0.1.1 (collaudo QA pre-v0.2.0)`
> **Audit vulnerabilità (`pip-audit`):** `non richiesto (usa --with-audit)` · **Moduli attivi:** `8` · **Pianificati:** `9` · **Errori architetturali:** `0` · **Moduli con vulnerabilità:** `0`
> *(Generato automaticamente da `dev/verifica_moduli.py` — strumento interno di officina, mai incluso nell'installer distribuito ai clienti.)*

---

## 1. Moduli Attivi nel Codice (`v0.1.4`)

| Modulo | Versione | Stato Effettivo | Autonomo | Dipendenze | Retrocompatibile da | Compat. Sviluppo | Fascia | Vulnerabilità / Note |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **`core-config`**<br>Configurazione, Versione & Percorsi Dati | `v0.1.1` | 🟢 `RILASCIATO` | ✅ SÌ | Nessuna | `v0.1.0` (DB≥`v1`) | ✅ SÌ | `CORE` | Nessuna nota |
| **`core-storage`**<br>Database SQLite WAL, Migrazioni, Archivio & DPAPI | `v0.1.1` | 🟢 `RILASCIATO` | 🔗 NO | `core-config >=0.1.0` | `v0.1.0` (DB≥`v1`) | ✅ SÌ | `CORE` | Nessuna nota |
| **`core-accounting`**<br>Motore Contabile, Validatori, Regole, Smart Merge & Riconciliazione Base | `v0.1.1` | 🟢 `RILASCIATO` | 🔗 NO | `core-config >=0.1.0`, `core-storage >=0.1.1` | `v0.1.0` (DB≥`v3`) | ✅ SÌ | `CORE` | Nessuna nota |
| **`core-pipeline`**<br>Scrematura Locale, Qualita Scansioni, Splitter, Coda & Gemini AI | `v0.1.1` | 🟢 `RILASCIATO` | 🔗 NO | `core-config >=0.1.0`, `core-storage >=0.1.1`, `core-accounting >=0.1.1` | `v0.1.0` (DB≥`v3`) | ✅ SÌ | `STARTER` | Nessuna nota |
| **`core-sync`**<br>Sync Sicuro 2 PC via Cartella Cloud Condivisa | `v0.1.1` | 🟢 `RILASCIATO` | 🔗 NO | `core-config >=0.1.0`, `core-storage >=0.1.0`, `core-accounting >=0.1.0` | `v0.1.0` (DB≥`v1`) | ✅ SÌ | `STARTER` | Nessuna nota |
| **`core-api`**<br>Server FastAPI & Rotte REST Locali | `v0.1.1` | 🟢 `RILASCIATO` | 🔗 NO | `core-config >=0.1.0`, `core-storage >=0.1.1`, `core-accounting >=0.1.1`, `core-pipeline >=0.1.1`, `core-sync >=0.1.0` | `v0.1.0` (DB≥`v3`) | ✅ SÌ | `CORE` | Nessuna nota |
| **`core-ui`**<br>Interfaccia Web Multi-Finestra HTML/CSS/JS Nativa | `v0.1.1` | 🟢 `RILASCIATO` | 🔗 NO | `core-api >=0.1.1` | `v0.1.0` (DB≥`v3`) | ✅ SÌ | `CORE` | Nessuna nota |
| **`dist-installer`**<br>Installer Windows Inno Setup (.exe) & Avvio Pulito | `v0.1.1` | 🟢 `RILASCIATO` | ✅ SÌ | `core-config >=0.1.0`, `core-api >=0.1.0`, `core-ui >=0.1.0` | `v0.1.0` (DB≥`v1`) | ✅ SÌ | `CORE` | Nessuna nota |

---

## 2. Moduli Pianificati in Roadmap (`v0.2.0` → `v1.0.0`)

| Modulo | Target | Stato | Autonomo | Dipendenze Richieste | Schema DB Min. | Fascia | Note Architetturali |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :--- |
| **`ing-fatturapa`**<br>Lettore Locale FatturaPA XML / P7M (Costo AI = 0 EUR) | `0.2.0-pianificato` | 📋 `PIANIFICATO` | ✅ SÌ | `core-storage >=0.2.0`, `core-accounting >=0.2.0` | `v4` | `STARTER` | Task V02-01: estrazione deterministica 0 EUR di XML/P7M, natura_iva, codici articolo multipli e DatiDDT. |
| **`ing-watch-folder`**<br>Cartella Osservata (Watch Folder) & Centralino Livello 0 | `0.2.0-pianificato` | 📋 `PIANIFICATO` | 🔗 NO | `core-pipeline >=0.2.0`, `ing-fatturapa >=0.2.0` | `v4` | `STARTER` | Task V02-02: presa in carico auto scanner, Client METEL, Sacchi DOQ e MEF DocSync. |
| **`ing-email-pec`**<br>Connettore Email / PEC (IMAP con DPAPI) | `0.2.0-pianificato` | 📋 `PIANIFICATO` | 🔗 NO | `core-storage >=0.2.0`, `core-pipeline >=0.2.0`, `ing-fatturapa >=0.2.0` | `v4` | `STARTER` | Task V02-03: download allegati PDF/XML/P7M con credenziali DPAPI mai esportate su Sync. |
| **`mod-reconcile-prices`**<br>Riconciliazione Avanzata, Articoli, Storico Prezzi & Bobine | `0.3.0-pianificato` | 📋 `PIANIFICATO` | 🔗 NO | `core-storage >=0.2.0`, `core-accounting >=0.2.0`, `ing-fatturapa >=0.2.0` | `v4` | `PRO` | Roadmap v0.3.0: controllo riga-per-riga DDT<->Fatture, allerta rincari e registro bobine. |
| **`bridge-danea`**<br>Ponte Danea Easyfatt Desktop (MOD-05) | `0.3.0-pianificato` | 📋 `PIANIFICATO` | 🔗 NO | `core-accounting >=0.2.0`, `mod-reconcile-prices >=0.3.0` | `v4` | `ADDON / PRO` | Excel nuovi articoli/prezzi + Easyfatt-XML (<H>/<D> scarico cantiere) + Ponte HTTP Prodotti.xsd. |
| **`mod-metel`**<br>Parser Listini METEL (020/021/022), ETIM Gratis & Export Grossisti 0 EUR (MOD-07) | `0.3.0-pianificato` | 📋 `PIANIFICATO` | ✅ SÌ | `core-storage >=0.2.0`, `ing-watch-folder >=0.2.0` | `v4` | `PRO` | Parser Python puro stdlib BYO-Subscription + ETIM Italia gratuito + Marchiol .DD0 / ANGAISA .ANG. |
| **`mod-cantieri`**<br>Gestione Cantieri, Materiali, Ore & Pre-Fattura (MOD-01) | `0.4.0-pianificato` | 📋 `PIANIFICATO` | 🔗 NO | `core-storage >=0.2.0`, `mod-reconcile-prices >=0.3.0` | `v4` | `PRO` | Richiede record_uuid stabile su righe (predisposizione m004 in v0.2.0). |
| **`mod-banca-comm`**<br>Estratti Conto 1-a-Molti (Amazon/Cumulativi) & Distinta Commercialista (MOD-06) | `0.4.0-pianificato` | 📋 `PIANIFICATO` | ✅ SÌ | `core-storage >=0.2.0`, `ing-fatturapa >=0.2.0` | `v4` | `ADDON` | Import locale CSV/Excel bancari senza password + algoritmo Cerca-Somma + export Excel/PDF. |
| **`mod-licensing-auth`**<br>Licenze Ed25519 Offline 7/14gg, Multi-Utente MASTER->Operatori & Audit (COM-05/25) | `1.0.0-pianificato` | 📋 `PIANIFICATO` | 🔗 NO | `core-config >=0.2.0`, `core-storage >=0.2.0`, `core-api >=0.2.0` | `v4` | `CORE` | Prese vuote entitlements.py + auth_guard.py + audit_log posate in v0.2.0; attivazione in Tappa 3. |

---

## 3. Grafo delle Dipendenze tra Moduli

```mermaid
flowchart LR
    core_config["core-config (v0.1.1)"]
    core_storage["core-storage (v0.1.1)"]
    core_accounting["core-accounting (v0.1.1)"]
    core_pipeline["core-pipeline (v0.1.1)"]
    core_sync["core-sync (v0.1.1)"]
    core_api["core-api (v0.1.1)"]
    core_ui["core-ui (v0.1.1)"]
    dist_installer["dist-installer (v0.1.1)"]
    ing_fatturapa["ing-fatturapa (0.2.0-pianificato)"]
    ing_watch_folder["ing-watch-folder (0.2.0-pianificato)"]
    ing_email_pec["ing-email-pec (0.2.0-pianificato)"]
    mod_reconcile_prices["mod-reconcile-prices (0.3.0-pianificato)"]
    bridge_danea["bridge-danea (0.3.0-pianificato)"]
    mod_metel["mod-metel (0.3.0-pianificato)"]
    mod_cantieri["mod-cantieri (0.4.0-pianificato)"]
    mod_banca_comm["mod-banca-comm (0.4.0-pianificato)"]
    mod_licensing_auth["mod-licensing-auth (1.0.0-pianificato)"]
    core_storage --> core_config
    core_accounting --> core_config
    core_accounting --> core_storage
    core_pipeline --> core_config
    core_pipeline --> core_storage
    core_pipeline --> core_accounting
    core_sync --> core_config
    core_sync --> core_storage
    core_sync --> core_accounting
    core_api --> core_config
    core_api --> core_storage
    core_api --> core_accounting
    core_api --> core_pipeline
    core_api --> core_sync
    core_ui --> core_api
    dist_installer --> core_config
    dist_installer --> core_api
    dist_installer --> core_ui
    ing_fatturapa --> core_storage
    ing_fatturapa --> core_accounting
    ing_watch_folder --> core_pipeline
    ing_watch_folder --> ing_fatturapa
    ing_email_pec --> core_storage
    ing_email_pec --> core_pipeline
    ing_email_pec --> ing_fatturapa
    mod_reconcile_prices --> core_storage
    mod_reconcile_prices --> core_accounting
    mod_reconcile_prices --> ing_fatturapa
    bridge_danea --> core_accounting
    bridge_danea --> mod_reconcile_prices
    mod_metel --> core_storage
    mod_metel --> ing_watch_folder
    mod_cantieri --> core_storage
    mod_cantieri --> mod_reconcile_prices
    mod_banca_comm --> core_storage
    mod_banca_comm --> ing_fatturapa
    mod_licensing_auth --> core_config
    mod_licensing_auth --> core_storage
    mod_licensing_auth --> core_api
```

---

## 4. Esito Verifiche Automatiche (AST Import, Cicli & CVE)

- ⚠️ **AVVISO:** File codice non ancora assegnati ad alcun modulo: backend/storage/migrations/m004_fix_regole_versioni_fk.py, backend/storage/migrations/m005_v012_schema.py, backend/storage/migrations/m006_v013_ddt_key_partial_unique.py, frontend/js/formatters.js, frontend/js/pdf_viewer.js, frontend/js/views/trash_view.js
