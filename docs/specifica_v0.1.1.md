# Specifica di Miglioramento in Lavorazione — `v0.1.1` (Bozza Viva)

> **Scopo del file:** conserva le quadrature già decise durante l'analisi punto-per-punto (secondo il Flusso Standard in `GEMINI.md`), così è possibile cambiare PC (Casa ↔ Ufficio) o aprire una nuova chat riprendendo esattamente dal punto lasciato.
> **Stato generale:** Analisi in corso (**Modalità sola-diagnosi** — nessun codice `v0.1.1` ancora scritto; il branch dedicato `feat/v0.1.1` verrà aperto solo dopo la quadratura completa e `AUTORIZZO`).

---

## Scaletta dei 5 Punti (`v0.1.1`)

| Punto | Tema | Stato |
| :---: | :--- | :---: |
| **1** | Livello 1 — Precontrollo scansioni, blocchi grandi, qualità e multipagina | ✅ `QUADRATO` |
| **2** | Livello 2 — Lettura Gemini Flash/Pro, 35–50+ Template multi-tipo e Fatture UE/Extra-UE | 🔄 `IN_DISCUSSIONE` |
| **3** | Livello 3 — Guardie matematiche, regole dopo Gemini (anche su scansioni), `SET_DIVISORE` e visibilità correzioni | ⏳ `DA_ANALIZZARE` |
| **4** | Livello 4 — Controllo azienda, Smart Merge, unione manuale orfani e velocità revisione | ⏳ `DA_ANALIZZARE` |
| **5** | Bottoni `📋 Copia` (log, esito lotto, coda, scheda documento, riconciliazione, diagnostica) e filtri Log | ⏳ `DA_ANALIZZARE` |

---

## Contesto Operativo & Orizzonte Commerciale (Decisioni Trasversali Confermate)
- **Ingresso reale odierno:** quasi tutti i DDT vengono scansionati su carta anche in blocchi grandi; solo raramente arrivano PDF nativi (es. Comoli). Arrivano inoltre **fatture UE ed Extra-UE non in formato XML**.
- **Orizzonte commerciale (~12 mesi, mercato Italia/UE):**
  - Usare **esclusivamente librerie con licenze permissive** (`MIT` / `BSD` / `Apache 2.0`, mai GPL/AGPL).
  - Mantenere l'architettura **Local-First** (GDPR-friendly, dati solo sul PC del cliente, segreti cifrati DPAPI mai su Sync).
  - Introdurre gradualmente la predisposizione **multilingua (`i18n`)**, **multi-valuta (`EUR`, `USD`, `GBP`, `CHF`)**, **area fiscale (`IT` | `UE` | `EXTRA_UE`)** e parole chiave europee nel filtro locale (`invoice`, `delivery note`, `rechnung`, `lieferschein`, `facture`, `vat`, `mwst`, `tva`, ...).

---

## ✅ Punto 1 — QUADRATURA CONFERMATA (Livello 1: Precontrollo Scansioni & Blocchi Grandi)
1. **Riconoscimento tipo PDF:** distingue e mostra chiaramente `PDF nativo`, `Scansione`, `Misto`.
2. **Blocchi grandi oltre soglia — divisione automatica locale:**
   - Avviso chiaro prima di procedere oltre soglia consigliata (es. 25 pagine / 15 MB) con numero pagine e tempo stimato.
   - Se un plico supera il limite, il programma lo **divide automaticamente in locale** in sotto-blocchi ordinati (es. `parte 1/4: pag. 1-25`, `parte 2/4`, ...) senza bloccare l'utente.
3. **Controllo qualità, orientamento e numero pagine (locale gratuito con `Pillow` + conferma AI):**
   - Controlla numero pagine, orientamento (`/Rotate` e orizzontale vs verticale), fogli bianchi e scansioni riuscite male (nere/scure, sbiadite, risoluzione bassissima < 700 px).
   - **Opzione `[✓] Scarta fogli bianchi` (attiva di default):** i fogli bianchi (retro vuoto) vengono esclusi dal conteggio delle pagine utili del plico e non inviati a Gemini.
   - **Scansioni riuscite male:** avviso esplicito (*"ripeti la scansione o inserisci a mano"*) con scelta per singola pagina tra **`🗑️ Scarta dal plico`** (togliendola dal conteggio utile) e **`▶ Invia comunque a Gemini`**.
4. **Modalità esplicita in *Ingresso* (entrambi i casi soggetti ai controlli qualitativi!):**
   - **📄 `Documento singolo (1 file = 1 documento unico)`**: etichetta chiara che ogni file selezionato è trattato come un unico documento indivisibile (anche se multipagina), **sottostando comunque a tutti i controlli qualitativi locali** se è una scansione! (Proposta automaticamente per PDF nativi con testo.)
   - **📚 `Plico scansionato (più documenti nello stesso PDF)`**: divisione per pagina, controllo qualità, scarto fogli bianchi e ricomposizione multipagina.
5. **Abbinamento DDT multipagina sicuro (stesso plico + 2 blocchi distinti):**
   - **Unione automatica sicura** solo verificando **Fornitore + Tipo documento + Numero documento**.
   - Se pagina `N` segnala `ha_pagina_successiva = true` e pagina `N+1` non ha intestazione propria, verificare prima che non appartenga a un altro fornitore/numero; in caso di dubbio, mai fusione forzata → `DA_REVISIONARE` con pulsante **`🔗 Unisci a un altro documento`** nel dettaglio.
6. **Data e rete di salvataggio:**
   - Sulle scansioni ignorare `/CreationDate` (data scanner) per non falsare l'ordinamento; mostrare in coda la fonte reale della data.
   - Pulsante **`▶ Forza invio a Gemini`** sulle righe `SCARTATO_LOCALE` + nuova regola **`SCARTA_IN_LOCALE`** in `/regole`.

---

## 🔄 Punto 2 — IN DISCUSSIONE (Livello 2: Gemini Flash/Pro, 35–50+ Template e Fatture UE/Extra-UE)

### Proposta rielaborata pronta per conferma
- **Volumi reali:** ~20 template per DDT + template per **Fatture UE e Extra-UE non-XML** + fornitori che hanno layout differenti per tipi di documento differenti → facilmente **35–50+ template totali** (superando del tutto il vecchio limite a 12).
- **Scheda Template potenziata:** chiave `Fornitore + Tipo Documento (+ eventuale Variante)`, interruttore `Attivo/Disattivo`, `Area fiscale` (`IT` | `UE` | `EXTRA_UE`), `Parole di riconoscimento` (nome/P.IVA/VAT ID).
- **Selezione a 2 velocità:**
  1. *PDF con testo / Rielaborazione:* match locale su `Parole di riconoscimento` → invia a Gemini **solo** il template esatto di quel fornitore.
  2. *Scansioni pure:* prima lettura con top 8–10 template più usati; se Gemini rileva `(fornitore, tipo)` che ha un template approvato non incluso nel primo giro E il risultato è `SQUADRATURA` o `DA_REVISIONARE`, rilancia automaticamente un **secondo passaggio mirato con Gemini Flash** usando solo quel template esatto.
- **Flusso "Impara Fornitore" 1-clic:** `🧩 Proponi Template` apre una scheda leggibile modificabile (addio JSON grezzo) → `💾 Approva e salva Template` → `🔄 Rielabora con Flash` (anche scegliendo un template specifico).
- **Nuovi campi dallo schema Gemini:** `qualita_scansione` (`BUONA` | `SCARSA` | `ILLEGGIBILE`), `nota_scansione`, `valuta` (`EUR`, `USD`, `GBP`, `CHF`...), `area_fiscale` (`IT` | `UE` | `EXTRA_UE`).

### ❓ Domande aperte da cui riprendere in Ufficio per chiudere il Punto 2
1. **Fatture UE / Extra-UE (non XML):** arrivano solo in Euro o anche in altre valute (`USD`, `GBP`, `CHF`)? Serve solo salvare la valuta originale oppure anche un campo cambio/controvalore in Euro?
2. **Logica Template a 2 velocità:** confermi il match locale per PDF con testo + secondo passaggio automatico mirato con Flash su scansioni che danno squadratura/revisione?
3. **`Gemini PRO`:** confermi di tenerlo solo su clic manuale (per non consumare quota Pro a sorpresa), oppure vuoi un'opzione attivabile in Impostazioni per fallback automatico sulle `SQUADRATURA`?

---

## ⏳ Appunti già raccolti per i Punti 3, 4 e 5 (da discutere dopo il Punto 2)
- **Punto 3:** applicare le regole utente anche *dopo* Gemini (così funzionano sulle scansioni!), attivare davvero `SET_DIVISORE`, mostrare un riquadro leggibile *"🔧 Correzioni automatiche applicate"* nel dettaglio documento.
- **Punto 4:** controllo azienda, Smart Merge, bottone `🔗 Unisci a un altro documento` per pagine orfane finite in blocchi separati, navigazione rapida tra documenti da revisionare.
- **Punto 5:** bottoni **`📋 Copia`** su Log applicativi (+ filtri `ERROR`/`WARN`/`INFO`), esito lotto, coda persistente, scheda documento (testata + motivo revisione + righe + correzioni), report riconciliazione e diagnostica sistema (sempre zero segreti).
