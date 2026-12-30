# Specifica Definitiva — `v0.1.2` (Collaudo Umano Edge Dark, Multipagina, Lucchetto/Undo, Comoli METEL & Localizzazione)

> **Stato:** **RILASCIATA in `v0.1.2`** *(documento storico consolidato nei task `V012-01` → `V012-07` in `CODA_LAVORI.md`; versione corrente del ramo: `v0.1.4` / `SCHEMA_VERSION = 6`)*.
> **Nota storica:** i vincoli pre-avvio riportati qui sotto risalgono alla fase di progettazione precedente al rilascio di `v0.1.2`; la migrazione effettivamente usata per i nuovi campi `v0.1.2` è **`m005_v012_schema.py`** (`SCHEMA_VERSION = 5`, dopo `m004_fix_regole_versioni_fk.py`).

---

## 📌 Checklist Pre-Avvio Sviluppo `v0.1.2` (Tutte le Note di Specifica Chiuse ✅)

- ✅ **Nomi esatti colonne DDT Comoli:** acquisiti e registrati nel Gruppo A (`Numero articolo | Descrizione | Codice Bobina | UM | Q.tà | Prezzo/molt | Sconti | C. IVA | Importo` su 2 righe).
- ✅ **Tipo di carattere (*Font Family*) & Stile testi (`MAIUSCOLO` / `Originale`):** quadrati e registrati nel Gruppo E.
- ⏳ **Unico passaggio prima di aprire il branch `feat/v0.1.2` (Quality Gate `GEMINI.md`):**
  1. Consultare gli esiti delle 2 chat di ricerca già pronte (progettazione tecnica multipagina/UX + analisi piani Gemini/business).
  2. Completare e registrare nel verbale QA di `docs/collaudi/piano_collaudo_reale.md` gli ultimi 2 test `👤 [UTENTE]` di `v0.1.1` (`TC-02`/`TC-03` installer `.exe` con antivirus, `TC-50` Sync 2 PC Casa ↔ Ufficio).

---

## Scaletta dei 5 Gruppi Quadrati (`v0.1.2`)

| Gruppo | Tema | Punti coperti | Stato |
| :---: | :--- | :--- | :---: |
| **A** | Estrazione, Regola 4 su scansioni OCR/multipagina, Comoli METEL & bug dominio | `#3`, `#18`, `#19`, `#21`, `#22`, `#23`, `#27` + Comoli | ✅ `QUADRATO` |
| **B** | Contabilità (`Decimal` arrotondamenti), Destinatario & Griglia Tipi Secondari | `#7`, `#12a/b`, `#15`, `#17`, `#24`, `#25`, `#26`, `#28` | ✅ `QUADRATO` |
| **C** | Nuovo Layout Scheda (Variante 4 + 3), Affiancamento Edge Dark & PDF.js (`✋`/`↻`) | `#1`, `#2`, `#4`, `#5`, `#6`, `#10`, `#11`, `#13`, `#16`, `#20`, `#30`, `#31` | ✅ `QUADRATO` |
| **D** | Lucchetto 🔒 trasversale (stile Danea), Undo ↩ 3 livelli, `◀`/`▶` & Guida Scorciatoie | `#8`, `#9` + inversione `◀`/`▶` + tabella guida | ✅ `QUADRATO` |
| **E** | Localizzazione Date/Numeri per installazione, Data/Ora chiusura & Orologio Sidebar | `#14`, `#29` + data/ora + nota font | ✅ `QUADRATO` |

---

## ✅ Gruppo A — QUADRATO (Estrazione, Regola 4, Comoli METEL & Bug Dominio)

1. **Regola 4 su scansioni OCR sporche & DDT multipagina (`#3`, `#22` — casi `#277/#278/#280/#282/#283/#291`):**
   - **Distinzione PDF nativo vs Scansione:** su PDF nativo il testo digitale è esatto e la Regola 4 locale resta invariata al 100%; su **Scansioni** (anche con strato OCR dello scanner disallineato o macchiato di toner) non usare l'OCR grezzo dello scanner come veto assoluto contro Gemini Vision.
   - **Campo `evidenza_trasporto` validato deterministicamente:** aggiungere nello schema Gemini il campo esplicito `evidenza_trasporto` (la dicitura letta sul foglio es. *"D.D.T."*, *"Doc. di trasporto"*, *"Vettore"*, *"Causale vendita"*). La Regola 4 resta 100% inviolabile: se manca riferimento di trasporto valido **sia** nel testo locale **sia** in `evidenza_trasporto`, il documento resta `DA_REVISIONARE` (zero fallback ciechi su `DDT`).
   - **Accorpamento multipagina prima della Regola 4 + avviso pagina parziale:** su plichi con pagine consecutive dello stesso `fornitore + numero` (es. Pancani `Pag. 1 di 2` senza piede trasporto + `Pag. 2 di 2` con piede trasporto), non spezzare la chiave `ddt_key` tra `DA_REVISIONARE` e `DDT`: riunire le pagine nello stesso documento e applicare il verdetto definitivo Regola 4 sul documento completo. Se manca realmente la pagina successiva, mostrare avviso esplicito **`⚠️ Documento parziale (Pag. X di Y)`**.
   - **Template Pancani:** documentare il riquadro alto-sinistra stampato disallineato rispetto alle caselle e il piede trasporto presente solo sull'ultima pagina.
2. **Colonne senza griglia verticale & Sequenza Esatta DDT Comoli (`#18`, `#19` — casi `#285`, `#286`):**
   - **Scartata** la maschera grafica fissa sovrapposta (fragile su scansioni spostate di pochi mm o leggermente storte).
   - **Adottata:** potenziare **`🧩 Proponi Template`** affinché generi sempre la **mappa testuale esatta delle colonne da sinistra a destra** (segnalando quali colonne possono essere vuote e la posizione esatta dell'IVA).
   - **Sequenza esatta verificata sui DDT Comoli** *(intestazioni scritte su 2 righe, senza linee verticali)*:
     `Numero articolo` | `Descrizione` | `Codice Bobina` | `UM` | `Q.tà` | `Prezzo/molt` | `Sconti` | `C. IVA` | `Importo`
     *(Nota critica anti-slittamento per il Template Comoli: `C. IVA` si trova tra `Sconti` e `Importo`; quando `Sconti` è vuoto, il valore di `C. IVA` es. `22` o il divisore di `Prezzo/molt` es. `/100`, `/1000` non va MAI copiato in `Sconti`!)*
   - Le guardie deterministiche anti-IVA / anti-divisore della Regola 1 restano attive e inviolabili come rete di sicurezza.
3. **Codici Collo nelle note della riga articolo (`#21` — caso `#290` Comoli):**
   - Rimuovere i riferimenti `Collo ...` / `Rif. collo ...` dalla `descrizione` articolo (mantenendola pulita per Anagrafica Articoli `v0.3.0` ed export gestionali) spostandoli nelle **`note` della specifica riga articolo a cui appartengono**.
4. **Regola Comoli & Grossisti METEL (`codice_fornitore` + `codice_articolo` `AAABBBBBBBB`):**
   - Migrazione sicura **`m005_v012_schema.py`** (`SCHEMA_VERSION = 5`, dopo `m004_fix_regole_versioni_fk.py`): nuova colonna `codice_fornitore` nella tabella `righe`. *(Versione corrente del ramo: `SCHEMA_VERSION = 6` con `m006_v013_ddt_key_partial_unique.py`.)*
   - Opzione configurabile a livello di **Template fornitore** (*"Codice produttore METEL `AAABBBBBBBB` in testa alla descrizione"*):
     - Es. `"BTIF80RC btdin -contatto aux/scattato 1NO/NC 1mod"` → `codice_fornitore` = codice interno Comoli (dalla colonna `Codice`), `codice_articolo` = **`BTIF80RC`**, `descrizione` = **`btdin -contatto aux/scattato 1NO/NC 1mod`**.
   - Azione locale a **costo AI zero** per riapplicare la regola in modo sicuro (con backup e conferma) ai DDT Comoli già presenti in archivio.
5. **`DDT CIECO` anche con `0,00` (`#23` — caso `#292`):**
   - Estendere la rilevazione deterministica `DDT CIECO` in `smart_merge.py` anche quando `imponibile` e/o `totale_dichiarato` valgono `0.0` (non solo `None`) in presenza di righe tutte a prezzo `0.0`.
   - *(Evoluzione collegata annotata in `MIG-03` per `v0.3.0`: popolamento automatico prezzi `DDT CIECO ← Fattura` + pannello "Cose da fare sui documenti".)*
6. **Bug Poka-Yoke P.IVA diversa (`#27` — caso `#296`):**
   - Nascondere **sempre** il bottone `➕ Aggiungi agli alias della mia azienda` quando il motivo è una **P.IVA destinatario diversa** (lasciandolo visibile *solo* per varianti/abbreviazioni di ragione sociale senza conflitto P.IVA).
   - Su P.IVA diversa mostrare avviso rosso esplicito *"Documento intestato a un'altra azienda"* con accesso rapido a `🗑️ Scarta` / `💥 Elimina` (e futura predisposizione smistamento automatico multi-azienda via `azienda_id`).

---

## ✅ Gruppo B — QUADRATO (Contabilità, Destinatario & Griglia Tipi Secondari)

1. **Gestione arrotondamenti globale + granulare (`#7`):**
   - **Globale:** passare da `float`/`round()` bancario a calcolo esatto **`Decimal`** con arrotondamento commerciale italiano **`ROUND_HALF_UP`** (`0,005 → 0,01`), con coerenza visiva dei decimali sul netto unitario.
   - **Granulare (per fornitore/template):** opzione *"Arrotonda netto unitario a 2/3/4 decimali prima di moltiplicare per Q.tà"* vs *"Arrotonda solo il totale di riga"*.
2. **Normalizzazione automatica `Destinatario` (`#15`):**
   - Quando il destinatario letto dal foglio **supera** il controllo di corrispondenza con la propria azienda (P.IVA uguale o alias aziendale riconosciuto), uniformare automaticamente `destinatario_nome` alla ragione sociale anagrafica ufficiale salvata in Impostazioni, conservando nei metadati (`extra_json`) la stringa originale stampata dal fornitore per tracciabilità.
   - Se invece il destinatario **non** corrisponde (`#296`), non sovrascrivere mai il campo.
3. **Griglia unica in Impostazioni per Tipi Documento Secondari (`#17`, `#24`, `#25`, `#26`, `#28`):**
   - Tabella unica e chiara in Impostazioni dove ogni azienda sceglie il comportamento predefinito (**`DA_REVISIONARE`** | **`ARCHIVIA`** *(separato, senza allarme rosso, fuori dai conti/riconciliazione)* | **`SCARTA`**) per ciascun tipo:
     - `CONTO_VISIONE` (`#295`),
     - `OFFERTA` (`#294`),
     - `PREVENTIVO` (`#297`),
     - `LISTINO`,
     - `TRASFERIMENTO_INTERNO` (`#284`, spostamenti interni tra filiali del fornitore),
     - `ALLEGATO_COLLO` (`#293`, packing list / peso e volume collo — con possibilità di incollarlo al PDF del DDT madre via `🔗 Unisci`).
4. **Flag `💳 Pagato al ritiro` & Note festività (`#12a`, `#12b` — caso `#279`):**
   - **`#12a`:** campo `pagato_al_ritiro` (flag/nota discreta sul DDT quando compare `PAGATO` / `SALDATO` al banco), predisposto per evitare doppi pagamenti sulle fatture differite in `v0.3.0`.
   - **`#12b`:** note chiusura festività fornitori spostate in backlog futuro (`MIG-04`, `v1.1+`) senza appesantire il prompt attuale.

---

## ✅ Gruppo C — QUADRATO (Nuovo Layout Scheda Variante 4 + 3, Edge Dark & PDF.js)

*(Tutti i controlli visivi e di contrasto vanno verificati prioritariamente su **tema Dark** a finestra massimizzata su Edge, e verificati anche su tema Chiaro.)*

1. **Layout vincente scheda documento (Variante 4 + barra compatta/lucchetto Variante 3 — `#2`, `#5`, `#10`, `#11`, `#13`, `#16`, `#30`, `#31`):**
   - **Barra superiore su 1 riga:** `← Elenco` ben separato con divisore da `◀ Prec. | Succ. ▶` (`#13`, con avviso *"Hai modifiche non salvate"* prima di uscire), titolo documento + badge stato/lucchetto, e a destra solo le azioni essenziali (`⇄ Inverti PDF`, `◫ PDF` con stato attivo evidenziato `#11`, `🔒 Salva e chiudi` / `🔓 Sblocca`, `✅ Salva e prossimo ▶`, `Azioni ▾` per operazioni rare/distruttive).
   - **Striscia riassuntiva compatta stile Variante 3** da documento chiuso (`🔒`) + **3 schede pulite stile Variante 4** sopra le righe: **`📋 Righe (N)`** | **`🧾 Testata & Fiscale`** | **`🔧 Note & Correzioni (N)`** (con eventuale apertura automatica dell'avviso critico se `DA_REVISIONARE` / `SQUADRATURA`).
   - **Pannelli sinistro e destro 100% stessa altezza (`#30`):** in modalità affiancata entrambi i pannelli occupano esattamente la stessa altezza utile dello schermo (`calc(100vh - ...)`), anche quando il documento ha solo 2 righe, con **scorrimento interno indipendente** e zero doppio scroll della pagina esterna.
   - **Tasto `⇄ Inverti PDF`:** sposta il PDF a sinistra o a destra con 1 clic (preferenza ricordata per scheda/utente).
   - **Persistenza affiancamento (`#16`):** lo stato aperto/chiuso di `◫ Affianca PDF` resta memorizzato in `sessionStorage` mentre si scorre con `◀ Prec. / Succ. ▶`.
   - **Header PDF su 1 sola riga (`#2`, `#10`):** `PDF · Pag. X/Y · Zoom · ↻ 90° · ✋ · [Pagine] ✂️ · ✕` su un'unica riga compatta (risolvendo la regola CSS `.inline-row > input { flex: 1 1 220px }`).
   - **Sidebar ancorabile / a scomparsa (`#31`):** icona **`📌`** in cima al menu laterale per ancorare o sganciare la sidebar (ridotta a striscia slim con riapertura automatica al passaggio del mouse).
   - **Unica UI + interruttore *Dettagli tecnici* (`#5`):** nessuna doppia grafica tra test interni e Beta/Stable; una sola UI pulita con spunta discreta in Impostazioni `[ ] Mostra dettagli tecnici/diagnostici` (spenta di default) + badge `DEV` solo su porta `8766`.
2. **Fix UX rapidi (`#1`, `#4`, `#20`):**
   - **`#1`:** `#dragOverlay` attivato **solo** quando `e.dataTransfer.types` contiene `"Files"` (mai trascinando bottoni, link o testo interni) + chiusura garantita su `dragend`.
   - **`#4`:** scrollbar sottili (`7–8 px`) e coerenti col tema Dark/Chiaro su tutta l'app (`scrollbar-width: thin` + `::-webkit-scrollbar`).
   - **`#20`:** colonna `Codice` articolo allargata (`min-width` adeguata a codici METEL/Comoli) + colonna `Cod. Fornitore` visibile/opzionale + **tooltip e micro-legenda** sulle righe evidenziate in giallo (`row-mismatch`, es. *"Calcolato 112,50 € vs foglio 112,62 €"*).
3. **Viewer PDF.js Locale (`#6`):**
   - Sostituzione di `<iframe>` con **PDF.js locale** (file statici locali, zero Node.js, zero internet, licenza **Apache 2.0**): **manina col clic premuto (`✋`)**, zoom `Ctrl + rotella`, **`↻ Ruota 90°`** al volo (utile per scansioni storte tipo `#284`), e scrollbar sottili coordinate col tema anche nel pannello PDF.

---

## ✅ Gruppo D — QUADRATO (Lucchetto 🔒, Undo ↩ 3 Livelli, `◀`/`▶` & Tabella Guida Scorciatoie)

1. **Lucchetto 🔒 trasversale su tutto il progetto (`#9`):**
   - **Documenti:** nuovi / da sistemare aprono già sbloccati (`✏️`). Prima della chiusura del lucchetto (`🔒 Salva e chiudi OK`), se sono presenti note di avviso, errori non bloccanti o mancanze (es. nota pagina parziale, correzioni automatiche, DDT cieco), l'utente **accetta esplicitamente le note/mancanze residue** (*spunta di presa visione / conferma chiusura*), quindi si registra **`locked_at` (data e ora chiusura)** e campi + righe passano in **sola lettura** (bloccando anche Smart Merge). Sblocco volontario con bottone **`🔓 Sblocca modifica`** o scorciatoia **`F2`** / **`Shift+F11`**.
   - **Impostazioni critiche (Azienda/Sync), Regole & Template approvati:** protetti in lettura con `🔒` e sblocco esplicito per modificare, evitando modifiche accidentali.
2. **Sistema `↩ Undo / Annulla` a 3 livelli (`#8`):**
   - **Livello 1 (in scheda prima di salvare):** bottone `↩ Annulla` + `Ctrl+Z` su modifiche/righe non ancora salvate.
   - **Livello 2 (snapshot automatici pre-azione):** prima di ogni `Salva`, `Rielabora Flash/PRO`, `🔗 Unisci` o modifica Regole/Template, salvataggio automatico in `document_snapshots` (ultime 10 versioni) con bottone **`↩ Ripristina versione precedente`**.
   - **Livello 3 (Cestino recuperabile):** `💥 Elimina` esegue soft-delete (`deleted_at`) spostando nel **Cestino** con ripristino 1-clic (`↩ Ripristina`); svuotamento definitivo solo esplicito con doppia conferma.
3. **Inversione navigazione `◀` / `▶`:**
   - Fix in `backend/api/documents_routes.py`: **tasto sinistro `◀ Prec.`** decrementa ID (`#277 → #276`), **tasto destro `Succ. ▶`** incrementa ID (`#277 → #278`), con ID mostrato nel tooltip.
4. **Tabella Pratica di Utilizzo — Lucchetto, Undo & Scorciatoie (anche dentro l'app in `❓ Guida rapida`):**

| Funzione / Azione | Quando si usa | Come si attiva (Mouse / Tastiera) | Effetto & Paracadute |
| :--- | :--- | :--- | :--- |
| **Chiusura documento (`🔒`)** | A revisione finita, dopo aver corretto e **accettato eventuali note/mancanze** | Bottone `🔒 Salva e chiudi` (`Ctrl+Enter`) | Salva data/ora chiusura (`locked_at`), rende campi e righe **sola lettura**, blocca Smart Merge |
| **Sblocco modifica (`🔓`)** | Per ritoccare un documento già chiuso (o Impostazioni critiche / Regole) | Bottone `🔓 Sblocca` · **`F2`** o **`Shift+F11`** *(profilo stile Danea; `F11` nudo è riservato dal browser per schermo intero)* | Riabilita i campi in modifica (`✏️`) con cornice avviso e tasti `↩ Undo` / `🔒 Salva e chiudi` |
| **Salva senza chiudere** | Salvataggio intermedio mentre lavori sul documento | Bottone `💾 Salva` · **`Ctrl+S`** | Crea prima snapshot automatico (Liv. 2), salva le modifiche lasciando aperto |
| **Undo Liv. 1 (in scheda)** | Hai cancellato una riga o scritto un numero sbagliato prima di salvare | Bottone `↩ Annulla` · **`Ctrl+Z`** | Ripristina istantaneamente i valori dell'ultimo salvataggio |
| **Undo Liv. 2 (versione prec.)** | Vuoi tornare indietro dopo `Salva`, `Rielabora Flash/PRO` o `🔗 Unisci` | In `Azioni ▾` → **`↩ Ripristina versione precedente`** | Ripristina lo snapshot salvato prima dell'operazione *(ultime 10 versioni)* |
| **Undo Liv. 3 (Cestino)** | Hai eliminato un documento per sbaglio | Sezione **Cestino** → **`↩ Ripristina`** | Nessuna eliminazione irreversibile al primo clic; svuotamento definitivo solo con doppia conferma |
| **Documento precedente / succ.** | Scorrere i documenti uno dopo l'altro | **`◀ Prec.`** (`Alt+←`, decrementa ID) / **`Succ. ▶`** (`Alt+→`, incrementa ID) | Avvisa se ci sono modifiche non salvate; mantiene fisso lo stato `◫ PDF affiancato` |
| **Affianca / Chiudi PDF** | Aprire o chiudere il PDF accanto alle righe | Bottone `◫ PDF` (evidenziato) o **`✕`** nell'header PDF · **`Alt+P`** | Stessa altezza del pannello righe; `⇄ Inverti PDF` per spostarlo a sinistra o destra |
| **Zoom & Manina PDF** | Leggere cifre piccole o scansioni storte | **`Ctrl + Rotella`** (zoom) · **Clic sinistro premuto (`✋`)** (sposta) · **`↻ 90°`** | Funziona identico su Edge, Chrome e Firefox (PDF.js locale) |

*(In Impostazioni sarà possibile scegliere il **profilo scorciatoie** coerente col proprio gestionale di integrazione, es. Standard Windows/Web o Stile Danea.)*

---

## ✅ Gruppo E — QUADRATO (Localizzazione Date/Numeri, Data/Ora Chiusura, Font & Stile Testi)

1. **Profilo di Localizzazione per installazione (`#14`, `#29`):**
   - **DB SQLite:** resta sempre **ISO `YYYY-MM-DD`** per le date e **numeri puri standard** (`1234.56`) per importi/quantità.
   - **UI & Export (configurabile dall'amministratore per singola installazione/licenza):**
     - **Date:** default Italia **`GG/MM/AAAA`** (`03/12/2026`), più `GG/MM/AA` (anno ridotto `03/12/26`), `AAAA-MM-GG` e `MM/GG/AAAA`.
     - **Numeri:** default Italia/UE **`1.234,56`** (accettando sia `,` sia `.` dal tastierino numerico durante la digitazione), più profili pronti per Svizzera (`1'234.56`) e UK/USA (`1,234.56`).
2. **Data e ora compatta + Data/ora chiusura documento:**
   - **In sidebar:** data e ora compatta senza secondi (es. `27/12/2026 · 17:29`), nel formato data scelto, con **spunta in Impostazioni per nasconderla** (sparisce naturalmente anche quando la sidebar è richiusa).
   - **Su ogni documento chiuso:** registrazione e visualizzazione di **`🔒 Chiuso il GG/MM/AAAA HH:MM`** nel tooltip del badge e nel tab `Note & Correzioni`.
3. **Tipo di carattere (*Font Family*) & Stile testi estratti (`MIG-05`):**
   - **4 preset di font 100% offline** in *Impostazioni → Aspetto & UI* (verificati su tema Dark e Chiaro, con numeri `tabular-nums` allineati): *Sistema Moderno (`Inter / Segoe UI`)*, *Classico Ufficio*, *Alta Leggibilità* (caratteri più aperti) e *Tecnico* (monospaziato su codici e tabelle).
   - **Opzione `Stile testi estratti`:** scelta tra **`Mantieni struttura originale`** (default) e **`Converti tutto in MAIUSCOLO`** per i campi descrittivi/anagrafici (`fornitore`, `destinatario_nome`, `descrizione`, `codice_articolo`, `codice_fornitore`, `unita_misura`), senza mai toccare email, percorsi file o PDF originali.
