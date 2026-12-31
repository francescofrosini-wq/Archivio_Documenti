# Specifica V02-01 — Lettore Locale FatturaPA (XML / P7M)

> **Versione target:** `v0.2.0` (`feat/v0.2.0-fatturapa`)
> **Stato:** Approvata (`V02-01` base già in `v0.1.5`; estensioni `MIG-19..MIG-22` approvate il `2026-12-31`)
> **Obiettivo:** Leggere in locale le fatture elettroniche italiane (`.xml` e firmate `.xml.p7m`) con **costo AI = 0 €**, applicando in modo deterministico tutte le Regole di Dominio prima di qualsiasi chiamata a Gemini Flash.

---

## 1. Perimetro Funzionale

- **Formati supportati:**
  - FatturaPA in chiaro: `.xml` (namespace SDI `FatturaPA` `v1.2` / `v1.2.1` / `v1.2.2`, versioni `FPA12` e `FPR12`).
  - FatturaPA firmata CAdES: `.xml.p7m` (estrazione del payload XML dalla busta PKCS#7/CMS).
- **Esclusioni esplicite (fuori perimetro V02-01):**
  - Invio/ricezione diretta tramite SDI o conservazione sostitutiva fiscale (`COM-04`).
  - Validazione crittografica completa delle firme/certificati CRL/OCSP online (ci limitiamo all'estrazione sicura del contenuto XML e ai controlli di integrità/struttura).
  - Lettura di altri tracciati europei (es. UBL/EN 16931), lasciata predisposta per fasi future (`COM-20`).

---

## 2. Sicurezza e Scrematura Locale (Regola 5)

Prima del parsing vero e proprio:

1. **Integrità file:** rifiuto immediato di file vuoti (`0 byte`), oltre il limite dimensione configurato, o privi di payload XML valido.
2. **Estrazione `.p7m`:** estrazione in memoria tramite parser sicuro (verifica disponibilità libreria già presente in `requirements.txt` prima di aggiungere nuove dipendenze; zero esecuzione di shell esterne/OpenSSL non gestite).
3. **Protezione XML (*Anti-XXE / XML Bomb*):** parsing obbligatoriamente sicuro (entità esterne, DTD e risoluzione rete disabilitate; uso di `defusedxml` oppure parser equivalente verificato).
4. **Deduplicazione SHA-256 doppia:**
   - hash del file originale caricato (`.xml` o `.xml.p7m`);
   - hash del payload XML estratto (evita doppioni se l'utente carica prima l'`.xml` e poi il `.p7m` della stessa fattura).
5. **Costo AI zero:** ogni XML/P7M valido esce dalla scrematura con **`needs_ai = False`**. Se il file è corrotto, illeggibile o con struttura sconosciuta, viene marcato come non valido o inviato in coda con stato `DA_REVISIONARE` e motivazione leggibile da ufficio.

---

## 3. Estrazione Deterministica dei Dati

### 3.1 Classificazione tipo documento (Regola 4)
Nessun fallback automatico su `DDT`. Mappatura esplicita da `DatiGeneraliDocumento/TipoDocumento`:

| Codice SDI | Tipo interno |
| :--- | :--- |
| `TD01`, `TD02`, `TD03`, `TD06`, `TD24`, `TD25`, `TD26`, `TD27` | `FATTURA` |
| `TD04`, `TD08` | `NOTA_CREDITO` |
| Qualsiasi altro codice o campo assente | `DA_REVISIONARE` |

### 3.2 Testata
- **Fornitore (`CedentePrestatore`):** `Denominazione` (o `Nome` + `Cognome`), `PartitaIVA` (`IdCodice`), `CodiceFiscale`, indirizzo sede.
- **Acquirente (`CessionarioCommittente`):** `PartitaIVA` / `CodiceFiscale` (per controlli futuri e multi-azienda `MOD-04`).
- **Documento:** `Numero`, `Data` (ISO `YYYY-MM-DD`), `Divisa`, `ImportoTotaleDocumento`.
- **Totali e IVA (`DatiRiepilogo`):** `ImponibileImporto`, `Imposta`, `AliquotaIVA`, `Natura` (es. `N3.2`, `N6.x` per `MOD-03`/`MOD-05`).
- **Pagamenti (`DatiPagamento`):** modalità, importo e `DataScadenzaPagamento` (se presenti).

### 3.3 Righe articolo (`DettaglioLinee`)
- `NumeroLinea`, `Descrizione`, `CodiceArticolo` (`CodiceTipo`, `CodiceValore`), `Quantita`, `UnitaMisura`, `PrezzoUnitario`, `PrezzoTotale`, `AliquotaIVA`, `Natura`.
- `ScontoMaggiorazione`: applicazione sconti/maggiorazioni rispettando la **Regola 1** (campo `sconti = '0'` se assente/vuoto; mai valori di aliquota IVA dentro `sconti`; eventuali divisori gestiti solo in `moltiplicatore`).
- `codice_bobina`: estratto solo se presente un codice puramente numerico e univoco per riga; scartati codici collo/imballo `AB12345` (**Regola 2**).

### 3.4 Riferimenti DDT (`DatiDDT`)
- Estrazione di `NumeroDDT`, `DataDDT` e `RiferimentoNumeroLinea` (se presenti) per preparare la riconciliazione automatica DDT ↔ Fattura (`v0.3.0`).

### 3.5 Verifica Squadratura (Regola 3)
- Confronto tra somma righe calcolata e importo di riferimento con tolleranza **`0.05 EUR`**, con precedenza rigorosa di **`imponibile`** su **`totale_dichiarato`**.
- Se la differenza supera `0.05 EUR`, il documento viene marcato `SQUADRATURA` / `DA_REVISIONARE` con dettaglio numerico in italiano chiaro.

---

## 4. Architettura e File Coinvolti

1. **Nuovo modulo:** `backend/ingestion/fatturapa_parser.py` (~250–350 righe max)
   - `extract_xml_from_p7m(data: bytes) -> bytes`
   - `parse_fatturapa_xml(xml_bytes: bytes, filename: str) -> Dict[str, Any]`
   - Normalizzazione deterministica coerente con le Regole 1–4.
2. **Integrazione pipeline:** `backend/pipeline/local_screening.py`
   - Riconoscimento estensione `.xml` / `.p7m` prima di `validate_pdf_integrity`.
   - Valorizzazione `needs_ai = False` per i file strutturati validi e doppio controllo SHA-256.
3. **Test automatici locali:** `tests/test_fatturapa_parser.py`
   - Fixture sintetiche (senza dati reali aziendali): `TD01` semplice, `TD24` con `DatiDDT`, `TD04` Nota di Credito, XML con sconti e arrotondamenti, file `.p7m` valido, XML corrotto/non FatturaPA, test anti-XXE, test Regole 1–4.

---

## 5. Criteri di Accettazione

- [ ] XML e `.xml.p7m` validi letti con `needs_ai = False` (zero chiamate Gemini).
- [ ] Doppio controllo SHA-256 impedisce l'archiviazione duplicata XML + P7M dello stesso documento.
- [ ] Tutti i test in `tests/test_fatturapa_parser.py` verdi (`pytest`).
- [ ] `Ruff` pulito e zero regressioni sulla suite esistente (`191 passed`).
- [ ] Nessun fallback automatico su `DDT` per tipi documento sconosciuti.

---

## Note

- **2026-12-31:** Creazione specifica iniziale `V02-01` su richiesta utente (`AUTORIZZO`).
- **2026-12-31 (`AUTORIZZO`):** Consolidate le estensioni post-collaudo `MIG-19`..`MIG-22` (`V02-01b`..`V02-01d`) sul branch `feat/v0.2.0-fatturapa`. La revisione complessiva *Lucchetto & Stati* (`IN MODIFICA` / `OK` / `SQUADRATURA`) resta separata in un capitolo dedicato trasversale.
- **Dipendenza esterna opzionale:** prima di introdurre `defusedxml` o simili in `requirements.txt`, verificare il risultato di `pip-audit` secondo la regola dipendenze/VEX in `GEMINI.md`.
- **2026-12-31 (`Promemoria per v0.2.0 / rifinitura UI`):** il modello anteprima **Standard** deve avere una grafica nostra distinta e non essere quasi uguale al modello **Ministeriale / AssoSoftware** (e verificare che anche la stampa sia pulita e professionale).

---

## 6. Estensioni Approvate Post-Collaudo (`MIG-19`..`MIG-22`)

### 6.1 `V02-01b` — Supporto `.zip` (`MIG-19`) + Precontrollo incrementale & `FileMetadati` (`MIG-20`)
- **Spacchettamento `.zip` lato backend** (`/api/upload/precheck` e `/api/upload/batch`):
  - Tetti anti zip-bomb: max **`200` file** per archivio e max **`100 MB`** totali decompressi (+ controllo rapporto compressione anomalo e singolo file entro i limiti).
  - Anti path-traversal: solo nome file pulito (`Path(name).name`), ignorate cartelle di sistema (`__MACOSX`, `.DS_Store`).
  - Filtro estensioni: accettati solo `.pdf`, `.xml`, `.p7m` (niente `.zip` annidati o script/eseguibili); eventuali file extra non documentali (`.txt`, `.html`, ricevute) vengono **ignorati con nota informativa** senza bloccare le fatture valide.
- **Precontrollo incrementale `/ingresso`:**
  - Trascinando/selezionando altri file a precontrollo aperto, i nuovi file vengono **accodati automaticamente** a `pendingFiles` (evitando duplicati identici nome+dimensione), con pulsante **`✕` su ogni riga** per rimuovere il singolo file prima della conferma.
- **Colonna `Tipo file` & `FileMetadati` SDI:**
  - Colonna `Tipo PDF` rinominata in **`Tipo file`** (`PDF Nativo`, `PDF Scansione`, `PDF Misto`, `FatturaPA XML`, `FatturaPA P7M`, `Archivio ZIP`, `Metadati SDI`, `Non valido`).
  - I file `..._MT_...xml` (`<FileMetadati>` SDI) vengono riconosciuti in locale e scartati a `0 €` con messaggio informativo da ufficio (`File metadati SDI: nessuna fattura da importare, ignorato a 0 €`).

### 6.2 `V02-01c` — Anteprima & Stampa Affiancata FatturaPA (`MIG-21`)
- In `/documenti/:id`, se il file archiviato è `.xml` o `.p7m` (sbustato in locale), sostituire `PDF.js` con un'**anteprima HTML leggibile** + pulsante **`🖨️ Stampa`** (stampa sempre su sfondo bianco pulito anche con tema Dark).
- In `/impostazioni`, selettore **Modello anteprima FatturaPA** a 3 scelte:
  1. **Standard Chiaro** *(predefinito)*
  2. **Ministeriale / AssoSoftware**
  3. **XSL personalizzato** (con parser XML sicuro anti-XXE).

### 6.3 `V02-01d` — `Bobina` condizionale & `/documenti` a Tab (`MIG-22`)
- **`🧵 Bobina` condizionale:** bottone/colonna visibili in barra solo su `DDT`, `BOLLA_RESO`, `CONTO_VISIONE` o se almeno una riga ha già un `codice_bobina` valorizzato (nascosti su Fatture/Note di Credito prive di bobine).
- **Tab rapidi in `/documenti`:** barra in alto con **`Tutti` · `DDT` · `Fatture` · `Note Credito / Resi` · `⚠️ Da controllare`** (con contatore) + badge colorati per tipo e stato.
- *(Nota: la revisione `IN MODIFICA` vs `OK` / `Lucchetto` è stralciata in un capitolo dedicato trasversale a tutta l'app.)*
