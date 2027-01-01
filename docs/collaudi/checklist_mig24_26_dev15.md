# Checklist Test — `MIG-24`, `MIG-25`, `MIG-26`, `DEV-15`

> Elenco test automatici (`pytest` / API) e su browser reale (`DEV 8766` su Chrome) che l'assistente eseguirà per verificare ogni modifica concordata il `2027-01-01`.

## 1. `MIG-24` — Cestino, Duplicati, Pulizia File Fisici & Conservazione
- [x] **T24-01 (Unit/API):** `find_document_by_sha256(sha, include_deleted=False)` ignora il Cestino; con `include_deleted=True` trova il documento cestinato (PDF/XML/P7M).
- [x] **T24-02 (API):** Upload / precontrollo di un file identico già nel Cestino restituisce avviso esplicito (`in_trash: true`, `trashed_doc_id`) invece di creare silenziosamente un duplicato.
- [x] **T24-03 (Unit/API):** Ripristino dal Cestino quando esiste già un documento attivo con lo stesso `ddt_key` **o** `pdf_sha256` restituisce conflitto **`409 Conflict`** con ID documento attivo e **non** azzera `ddt_key`.
- [x] **T24-04 (Unit/API):** `delete_document(doc_id)` (`permanent=true`) elimina anche il file fisico PDF/XML/P7M su disco **solo** se nessun'altra riga nel DB (attiva o cestinata) punta allo stesso percorso.
- [x] **T24-05 (Unit/API):** Se due record condividono lo stesso `pdf_path`, eliminare definitivamente uno **mantiene** il file fisico intatto finché esiste l'altro record.
- [x] **T24-06 (Unit/API):** `empty_trash()` rimuove righe + file fisici non referenziati e restituisce `removed_count`, `removed_files_count`, `freed_bytes`.
- [x] **T24-07 (API/UI):** `GET /api/trash` restituisce `stats` (`count`, `old_count` > 30 gg, `total_bytes`, `total_mb`). La vista `/cestino` mostra l'avviso discreto se ci sono documenti oltre 30 gg o peso significativo e mostra lo spazio occupato (`1 documento` singolare verificato su Chrome).
- [x] **T24-08 (Browser Chrome):** Verificato su `DEV 8766` (`/cestino` e `/documenti`, zero errori console).

## 2. `MIG-25` — Salvataggio Automatico / Bozze Anti-Crash (`draft_store.js`)
- [x] **T25-01 (Unit/Browser):** Modifica campo su `/documenti/102` → dopo ~3.2s la bozza è salvata in `localStorage` sotto chiave `archivio_draft:doc:102`.
- [x] **T25-02 (Browser):** Ricarica pagina (`Ctrl+F5`) dopo modifica non salvata → compare banner *"Trovata bozza non salvata delle 10:53. — [↩ Ripristina bozza] [Scarta]"*.
- [ ] **T25-03 (Browser):** Clic su **`Ripristina bozza`** ripristina campi/righe e mantiene `isDirty === true` + compatibilità con Undo/Redo (`↺`/`↻`).
- [x] **T25-04 (Browser):** Clic su **`Scarta`** rimuove subito la bozza da `localStorage` (`[]`) e lascia il documento pulito.
- [x] **T25-05 (Sicurezza):** `stripSensitiveFields()` esclude regex `pass|pwd|secret|token|api_?key|credential` prima di ogni scrittura in `localStorage`.
- [ ] **T25-06 (Conflitto):** Se il record sul DB ha `updated_at` più recente della bozza, il banner avvisa prima di sovrascrivere.

## 3. `MIG-26` — UX `Salva` / `Blocca`, Versioni e Banner `ORIGINALE_XML`
- [x] **T26-01 (Browser):** Etichette sempre fisse: `💾 Salva` (disabilitato se pulito) e `🔒 Blocca` (verificato che **non** cambia in `Salva e blocca` nemmeno dopo modifiche).
- [x] **T26-02 (Browser):** Clic su `🔒 Blocca` con modifiche non salvate apre popup chiaro (*Modifiche non salvate* — *Annulla* / *Conferma*).
- [x] **T26-03 (Unit/API):** Importazione FatturaPA XML/P7M crea snapshot immutabile `ORIGINALE_XML` che sopravvive anche dopo 15 salvataggi successivi (`test_mig26_original_xml.py`).
- [x] **T26-04 (API/Browser):** Mini-elenco **`↩ Versioni`** verificato nel menu `Azioni ▾` (`↩ Versioni (1)`).
- [x] **T26-05 (Unit/API):** Modificando un campo XML `xml_modified_from_original` passa a `True`; riportandolo identico (a mano o via snapshot `ORIGINALE_XML`), torna `False` automaticamente (`test_mig26_original_xml.py`).

## 4. `DEV-15` — Sistema Informativo verso il Cliente
- [ ] **T15-01 (Audit UI):** Conferme rapide usano toast in alto a destra (3–4s), stati persistenti usano banner fissi, azioni distruttive/rischiose usano popup di conferma.
- [ ] **T15-02 (Audit testi):** Nessun gergo tecnico nei messaggi principali utente di `/cestino`, `/ingresso` e `/documenti/<id>` (`SHA-256`, `ddt_key`, stacktrace assenti; dettagli tecnici solo opzionali/log).
- [ ] **T15-03 (Pre-Beta):** Rimozione dicitura *"costo AI zero"* (`DEV-13`) prima della Beta esterna.
