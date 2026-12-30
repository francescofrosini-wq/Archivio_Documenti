# Specifica Definitiva — `v0.1.1` (Tutti i 5 Punti Quadrati ✅)

> **Stato:** **5/5 Punti QUADRATI ✅** — Consolidata nei task `V011-01` → `V011-06` in `CODA_LAVORI.md`.
> **Sviluppo:** il branch dedicato `feat/v0.1.1` e la scrittura codice partiranno **solo** dopo eventuale ulteriore affinamento architetturale (multi-postazione/rete) e successivo `AUTORIZZO <ID>` sui task di coda.

---

## Scaletta dei 5 Punti (`v0.1.1`)

| Punto | Tema | Stato |
| :---: | :--- | :---: |
| **1** | Livello 1 — Precontrollo scansioni, blocchi grandi, qualità e multipagina | ✅ `QUADRATO` |
| **2** | Livello 2 — Lettura Gemini Flash/Pro, 35–50+ Template multi-tipo, cambio layout e Fatture UE/Extra-UE | ✅ `QUADRATO` |
| **3** | Livello 3 — Guardie matematiche, regole dopo Gemini (anche su scansioni), `SET_DIVISORE` e visibilità correzioni | ✅ `QUADRATO` |
| **4** | Livello 4 — Controllo azienda, Smart Merge, unione manuale orfani e velocità revisione | ✅ `QUADRATO` |
| **5** | Bottoni `📋 Copia`, filtri Log e Impostazioni in 4 sezioni (UI + Comportamento AI) | ✅ `QUADRATO` |

---

## Contesto Operativo & Orizzonte Commerciale (Decisioni Trasversali Confermate)
- **Ingresso reale odierno:** quasi tutti i DDT vengono scansionati su carta anche in blocchi grandi; solo raramente arrivano PDF nativi (es. Comoli). Arrivano inoltre **fatture UE ed Extra-UE non in formato XML**.
- **Orizzonte commerciale (Italia → UE):**
  - Esclusivamente librerie con licenze permissive (`MIT` / `BSD` / `Apache 2.0`, mai GPL/AGPL) verificate da `pip-licenses` + controllo vulnerabilità `pip-audit`.
  - Architettura **Local-First & Privacy-First** (dati solo sul PC del cliente, segreti cifrati DPAPI mai su Sync, NO ERP fiscale/SdI).
  - Predisposizione graduale per **multilingua (`i18n`)**, **multi-valuta (`EUR`, `USD`, `GBP`, `CHF`)**, **area fiscale (`IT` | `UE` | `EXTRA_UE`)** e parole chiave europee nel filtro locale.
- **Predisposizione Fondamenta Multi-Postazione & Multi-Azienda ("Tubi Vuoti" in `m003_v011_schema.py`):**
  - Aggiunta silenziosa delle 4 colonnine automatiche **`record_uuid`**, **`updated_at`**, **`updated_by_device`** e **`azienda_id`** *(default `'DEFAULT'`)* sulle tabelle principali (`documenti`, `regole`, `template_fornitore`), così ogni futuro Sync incrementale tra 2+ PC, Edizione Server LAN/PostgreSQL o Multi-Azienda potrà operare senza mai rifare lo schema né perdere dati.
  - Predisposizione configurazione `modalita_rete` in `backend/config.py` (`LOCAL_SINGLE`, `LOCAL_SYNC`, futura `LAN_SERVER`).

---

## ✅ Punto 1 — QUADRATO (Livello 1: Precontrollo Scansioni & Blocchi Grandi)
1. **Riconoscimento tipo PDF:** distingue e mostra chiaramente `PDF nativo`, `Scansione`, `Misto`.
2. **Blocchi grandi oltre soglia — divisione automatica locale:**
   - Avviso chiaro prima di procedere oltre soglia configurabile (default 25 pagine / 15 MB) con numero pagine e tempo stimato.
   - Divisione automatica in locale in sotto-blocchi ordinati (es. `parte 1/4: pag. 1-25`, `parte 2/4`, ...) senza bloccare l'utente.
3. **Controllo qualità, orientamento e numero pagine (locale gratuito con `Pillow` + conferma AI):**
   - Controlla numero pagine, orientamento (`/Rotate` e orizzontale vs verticale), fogli bianchi e scansioni riuscite male (nere/scure, sbiadite, risoluzione < 700 px).
   - **Opzione `[✓] Scarta fogli bianchi` (attiva di default):** esclude i retro vuoti dal conteggio pagine utili e dall'invio a Gemini.
   - **Scansioni riuscite male:** avviso esplicito (*"ripeti la scansione o inserisci a mano"*) con scelta per singola pagina tra **`🗑️ Scarta dal plico`** e **`▶ Invia comunque a Gemini`**.
4. **Modalità esplicita in *Ingresso* (entrambe soggette ai controlli qualitativi):**
   - **📄 `Documento singolo (1 file = 1 documento unico)`**: documento indivisibile anche se multipagina (proposta automaticamente per PDF nativi con testo), sempre soggetto ai controlli qualitativi se scansionato.
   - **📚 `Plico scansionato (più documenti nello stesso PDF)`**: divisione per pagina, controllo qualità, scarto fogli bianchi e ricomposizione multipagina.
5. **Abbinamento DDT multipagina sicuro (stesso plico + 2 blocchi distinti):**
   - Unione automatica sicura solo verificando **Fornitore + Tipo documento + Numero documento**.
   - Se pagina `N` segnala `ha_pagina_successiva = true` e pagina `N+1` non ha intestazione propria, verificare prima che non appartenga a un altro fornitore/numero; in caso di dubbio, mai fusione forzata → `DA_REVISIONARE` con pulsante **`🔗 Unisci a un altro documento`**.
6. **Data e rete di salvataggio:**
   - Sulle scansioni ignorare `/CreationDate` (data scanner) per non falsare l'ordinamento; mostrare in coda la fonte reale della data.
   - Pulsante **`▶ Forza invio a Gemini`** sulle righe `SCARTATO_LOCALE` + nuova regola **`SCARTA_IN_LOCALE`** in `/regole`.

---

## ✅ Punto 2 — QUADRATO (Livello 2: Gemini Flash/Pro, 35–50+ Template, Cambio Layout & Fatture UE/Extra-UE)
1. **Valute e Area Fiscale (porta aperta per l'Europa):**
   - Campi `valuta` (default `EUR`, aperta a `USD`, `GBP`, `CHF`...) e `area_fiscale` (`IT` | `UE` | `EXTRA_UE`).
   - Campi facoltativi `tasso_cambio` e `controvalore_eur`: **nascosti nella UI quando il documento è in `EUR`** (zero ingombro nell'uso quotidiano italiano, pronti per clienti esteri/Extra-UE).
2. **Gestione 35–50+ Template Multi-Tipo (rimosso vecchio limite a 12):**
   - Chiave estesa: `Fornitore + Tipo Documento (+ eventuale Variante)`, interruttore `Attivo/Disattivo`, `Area fiscale`, `Parole di riconoscimento` (nome / P.IVA / VAT ID).
   - Flusso 1-clic **"Impara Fornitore"**: `🧩 Proponi Template` apre una scheda leggibile modificabile (addio JSON grezzo) → `💾 Approva e salva` → `🔄 Rielabora con Flash`.
3. **Selezione Template a 2 velocità:**
   - *PDF con testo / Rielaborazione:* match locale su `Parole di riconoscimento` → invia a Gemini **tutti i template attivi di quel fornitore** (tipicamente 2–3: DDT, Fattura, Nota di Credito) così non sbaglia mai tipo documento!
   - *Scansioni pure:* 1° passaggio con gli **8–10 template più usati**; se Gemini rileva un fornitore che ha template approvati non inclusi nel 1° giro **e** il documento va in `SQUADRATURA` o `DA_REVISIONARE`, rilancia automaticamente un **2° passaggio mirato con Gemini Flash** usando solo i template di quel fornitore.
4. **Autodifesa Cambio Layout del Fornitore:**
   - Se un documento elaborato *con* template va comunque in `SQUADRATURA` o `DA_REVISIONARE`, mostra l'avviso **`⚠️ Il template potrebbe non combaciare più con questo layout`** + 2 bottoni 1-clic: **`🔄 Riprova lettura libera (senza template)`** e **`🧩 Aggiorna / Crea Variante Template`**.
   - Contatore salute template: dopo 2–3 fallimenti consecutivi recenti sullo stesso template, mostra badge giallo **`⚠️ Layout forse cambiato`** in `/regole`.
5. **`Gemini PRO` (Opzione B confermata):**
   - Bottone manuale **`⚡ Rielabora PRO`** sempre disponibile **+** interruttore configurabile in Impostazioni **`[ ] Passa automaticamente a Gemini PRO in caso di SQUADRATURA`** *(spento di default per utenti base, attivabile con 1 clic da chi ha quota PRO)*.
6. **Nuovi campi dallo schema Gemini:** `qualita_scansione` (`BUONA` | `SCARSA` | `ILLEGGIBILE`), `nota_scansione`, `valuta`, `area_fiscale`, `nota_a_mano` *(facoltativo per eventuali scritte a matita a margine del DDT, predisposizione futura per `MOD-01`)*.

---

## ✅ Punto 3 — QUADRATO (Livello 3: Guardie Matematiche, Regole su Scansioni, `SET_DIVISORE` & Visibilità Correzioni)
1. **Regole utente eseguite anche DOPO Gemini:** così funzionano al 100% anche sui DDT scansionati su carta (applicando le regole su fornitore, destinatario, tipo, descrizioni e note estratte).
2. **`SET_DIVISORE` collegato realmente ai calcoli di riga** (con verifica matematica di coerenza rispetto a `importo_dichiarato`).
3. **Guardia moltiplicatore potenziata anche quando Gemini lascia `1.0`:** se su una riga `quantita × prezzo_netto` non quadra con `importo_dichiarato`, ma uno dei divisori validi (`/10`, `/100`, `/1000`, `/10000`) riporta l'importo entro `0,05 €`, corregge automaticamente il moltiplicatore e registra la correzione.
4. **Trasparenza totale senza falsi allarmi (Scelta A confermata):**
   - Riquadro informativo blu ben visibile in cima al dettaglio documento: **`🔧 Correzioni automatiche applicate`** (elenco chiaro di sconti fantasma azzerati, codici imballo scartati, moltiplicatori sistemati, regole applicate).
   - Se dopo le correzioni matematiche i conti quadrano entro `0,05 €`, il documento va direttamente in **`✅ OK`** con una discreta iconcina **`🔧`** in lista (zero falsi allarmi gialli). Se non quadra, resta sempre **`🔴 SQUADRATURA`**.

---

## ✅ Punto 4 — QUADRATO (Livello 4: Controllo Azienda, Smart Merge, Unione Orfani & Velocità Revisione)
1. **Pulsante `🔗 Unisci a un altro documento`:** nella scheda dettaglio, apre un selettore guidato (proponendo in cima i documenti dello stesso fornitore/data); dopo conferma unisce le righe (con Smart Merge anti-duplicati), accoda il PDF dell'orfano in fondo al PDF madre, ricalcola il totale ed **elimina il documento orfano**.
2. **Velocità di revisione:** pulsanti rapidi **`◀ Prec.`** e **`✅ Salva e vai al prossimo da revisionare ▶`** direttamente in alto nel dettaglio, per scorrere tutti i `DA_REVISIONARE` / `SQUADRATURA` uno dietro l'altro senza tornare all'elenco.
3. **Controllo intestatario azienda 1-clic:** nel banner *"Intestatario non corrisponde"*, bottone **`➕ Aggiungi questo nome agli alias della mia azienda`** per azzerare definitivamente i falsi allarmi su abbreviazioni/refusi OCR.
4. **Protezione Smart Merge sui documenti già `OK`:** impedisce di mescolare silenziosamente nuove righe dentro un documento già confermato `OK` se ricaricato per errore, segnalando l'evento in log/avviso.

---

## ✅ Punto 5 — QUADRATO (Bottoni `📋 Copia`, Filtri Log & Impostazioni in 4 Sezioni)
1. **Bottoni `📋 Copia` (con conferma visiva `✅ Copiato!` e fallback sicuro su `127.0.0.1`):**
   - **Log applicativi:** filtri **`Tutti` | `ERROR` | `WARN` | `INFO`** + filtro modulo + **`📋 Copia log filtrati`**;
   - **Diagnostica Sistema:** **`📋 Copia Diagnostica`** *(versione app, schema DB, stato Sync, conteggio documenti per stato, ultimi 20 errori/warning — **garantito zero API Key e zero password**)*;
   - **Ingresso & Coda:** **`📋 Copia esito lotto / coda`**;
   - **Dettaglio Documento:** **`📋 Copia scheda documento`** *(testata, stato, motivo revisione, correzioni automatiche e tabella righe)*;
   - **Riconciliazione:** **`📋 Copia report riconciliazione`**.
2. **Impostazioni riorganizzate in 4 sezioni personalizzabili:**
   - **🎨 Aspetto & Interfaccia (UI):** tema Chiaro/Scuro, **dimensione carattere** (`Normale` | `Grande` | `Molto grande`) e densità tabelle;
   - **🤖 Comportamento AI & Scansioni:** API Key DPAPI *(con avviso chiaro privacy piano Google Pay-As-You-Go)*, spunta fallback automatico `Gemini PRO` su `SQUADRATURA`, spunta `[✓] Scarta fogli bianchi`, soglia pagine/MB blocchi grandi;
   - **🏢 Profilo Azienda & Sync 2 PC:** nome, P.IVA, alias, cartella Sync, Esporta/Importa, Backup;
   - **📜 Log & Diagnostica:** filtri + `📋 Copia`.
