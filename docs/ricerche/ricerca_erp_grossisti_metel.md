# Ricerca Strategica & Tecnica (2025/2026): Gestionali Italiani, Grossisti & Standard METEL

> **Obiettivo del documento:** analisi approfondita basata su **documentazione ufficiale aggiornata 2025/2026** per preparare in anticipo la strategia di integrazione di **Archivio Documenti Pro** sui 3 pilastri richiesti:
> 1. **Gestionali / ERP italiani** usati da impiantisti elettrici, idraulici, artigiani e PMI (versioni, manuali, API/tracciati, cosa si integra e cosa resta a carico utente, come si integrano i software esistenti);
> 2. **Grossisti italiani** (export digitali strutturati a costo `0 €`, portali/client ufficiali, standard di filiera e aspetti legali sui template);
> 3. **METEL S.r.l. & ETIM** (abbonamenti, costi, regole legali/software house, automazione download massivo, tracciati `020`/`021`/`022`, librerie Python e valore pratico sul nostro software).
>
> *(Documento interno di ricerca in `docs/`: non entra mai nell'installer distribuito ai clienti.)*

---

## Sintesi Esecutiva — Le 5 Scoperte Più Importanti

> [!IMPORTANT]
> 1. **Dopo Danea Easyfatt, il connettore #1 assoluto è *Fatture in Cloud* (>600.000 clienti):** ha **API REST v2 pubbliche e gratuite su tutti i piani** (`developers.fattureincloud.it`) che creano sia nuovi articoli (`POST /products`) sia **DDT di carico (`POST /received_documents`, tipo `passive_delivery_note`)**, richiedendo solo il piano **Premium (300 €/anno)** lato cliente per avere il magazzino attivo.
> 2. **Un solo motore copre *Zucchetti Mago4* + *Perfetto (Antos)*:** il verticale n°1 degli impiantisti italiani (**Perfetto4 / Perfetto Cloud**) gira **nativamente sopra Mago4**, quindi un unico profilo XML/Excel (`ImportPurchaseDoc` + campo **Commessa/Cantiere**) li copre entrambi.
> 3. **Quasi tutti i grandi grossisti elettrici e ITS offrono già DDT strutturati a costo `0 €` (senza OCR né EDI costoso):** **Comoli Ferrari** (`.TXT` via email da *Web.up*), **Sacchi** (**DOQ System** gratuito scarica `.TXT`/`.CSV` in cartella locale → perfetto per la nostra *Watch Folder*!), **MEF** (**DocSync** scarica `.CSV`), **Marchiol** (`.DD0` con specifica **pubblica**!), **Rexel** (`.CSV`), **Sonepar/Barcella/Elettroveneta** (`.TXT` via email) e **Cambielli** (standard **ANGAISA `.ANG`** via email).
> 4. **METEL è automatizzabile al 100% in modo legale e a costo contenuto:** il **Client METEL** per scarico massivo automatico costa **240 €/anno (IVA inclusa)** per azienda e si può puntare direttamente sulla nostra **Watch Folder** (*modello BYO-Subscription*, zero vincoli di ridistribuzione). Il tracciato `021` (233 car.) + il nuovo **`022` (giugno 2025, con `METCOD` ed estensione a ITS/ferramenta)** risolvono in un colpo solo **codici `FFF AAAAAAAA`**, **moltiplicatori `/1000`**, **categorizzazione automatica ETIM (tabella italiana gratuita!)** e **controllo rincari grossista vs listino produttore**.
> 5. **Regola di dominio extra scoperta da Marchiol `.DD0`:** i contributi **RAEE / ECOBAT** si riferiscono sempre alla **singola unità** e non vanno moltiplicati/divisi col moltiplicatore di prezzo (`/100`, `/1000`).

---

# PARTE 1 — Gestionali / ERP Italiani: Mercato, Versioni, Manuali e Integrazioni

## 1.1 Mappa Reale del Mercato Impiantisti & PMI in Italia

In Italia operano circa **128.000 imprese impiantistiche** (elettriche ATECO 43.21 + idrauliche/HVAC 43.22) e oltre **300.000 PMI affini** (edilizia, serramenti, manutentori, officine). Ecco come sono distribuiti i gestionali reali:

| Fascia Aziendale | Gestionali Dominanti | Base Clienti Reale (Italia) | Rilevanza per Archivio Documenti Pro |
| :--- | :--- | :--- | :--- |
| **Micro / Ditte 1–3 pers.** | **Aruba Fatturazione**, **Fattura24**, **Fatture in Cloud (Standard)**, **Zucchetti Tieni il Conto** | **Fatture in Cloud:** >600.000 P.IVA<br>**Aruba:** leader low-cost FE | Quasi mai gestiscono un magazzino reale: qui *Archivio Documenti Pro* lavora come archivio/controllo DDT + export Excel articoli. |
| **Piccole PMI & Impiantisti 2–15 pers.** *(Fascia d'Oro)* | **Danea Easyfatt**, **Fatture in Cloud (Premium / Complete)**, **Passepartout Mexal** *(spesso tramite commercialista Passcom)*, **Planet Premium / Dylog** | **Danea Easyfatt:** >100.000 aziende<br>**Fatture in Cloud:** >600.000 P.IVA<br>**Gruppo TeamSystem:** >2,5M clienti | **Target principale:** troppi DDT per digitarli a mano, ma ERP enterprise troppo cari. **Danea + Fatture in Cloud** da soli coprono una quota enorme di questa fascia. |
| **PMI Impiantistiche Strutturate 10–80 pers.** | **Perfetto (Antos su Mago4)**, **Zucchetti Mago4 / Ad Hoc Revolution**, **TeamSystem Enterprise / Alyante**, **Wolters Kluwer Arca Evolution**, **Passepartout Mexal** | **Perfetto:** >400 aziende impiantistiche medio-grandi (verticale n°1)<br>**Zucchetti / TS / WK:** leader a valore | Usano listini METEL, commesse, multi-magazzino. Integrazioni pulite tramite **file tracciati (CSV/XML + Watch Folder)** o API dove già attive dal partner. |

---

## 1.2 Analisi Dettagliata per Singolo Gestionale (Versioni, API, File, Limiti)

### 1. Fatture in Cloud *(Gruppo TeamSystem)* — **PRIORITÀ #1 DOPO DANEA**
- **Piani & Prezzi Ufficiali (annuali, IVA escl.):**
  - *Forfettari* (48 €/1° anno, poi 96 €/a) e *Standard* (168 €/a): **NO magazzino**.
  - **Premium (300 €/a)** — 400 doc/a, 1.000 anagrafiche → **SBLOCCA IL MAGAZZINO** (carichi/scarichi, costo medio).
  - **Premium Plus (348 €/a)** — 800 doc/a, 2.500 anagrafiche, multiutenza.
  - **Complete (612 €/a)** — 3.000 doc/a, 5.000 anagrafiche, listini avanzati.
- **Documentazione & API REST v2:**
  - Portale ufficiale pubblico: `https://developers.fattureincloud.it` · OpenAPI/SDK Python (`fattureincloud-python-sdk`): `https://github.com/fattureincloud/openapi-fattureincloud`.
  - **Incluse gratis su tutti i piani** (OAuth 2.0 o Token manuale; ~300 req/5 min).
  - **Articoli via API:** `GET/POST/PUT /c/{company_id}/products` (`code`, `name`, `net_cost`, `measure`, `default_vat`, `stock: true`).
  - **DDT di carico / Arrivi Merce via API:** `POST /c/{company_id}/received_documents` con `type: "passive_delivery_note"` (supporta anche `expense`, `passive_credit_note`, `self_invoice`), completo di `entity` (fornitore) e `items_list` (`product_id`, `code`, `name`, `qty`, `net_price`, `vat`, `stock`).
- **Import via File:** Excel/CSV (`.xlsx`, consigliato ≤500 righe/file) **solo per Prodotti/Servizi**; **NON esiste import Excel per DDT passivi** → la strada maestra è l'**API REST v2**!
- **Gestione articoli mancanti (vantaggio enorme via API):** *Archivio Documenti Pro* può fare `GET /products` → creare prima i codici mancanti con `POST /products` (`stock: true`) → inviare il `passive_delivery_note` già agganciato a tutti i `product_id`!
- **Cosa resta a carico utente:** Piano **almeno Premium (300 €/a)** e rispetto soglie doc/anno (attivi + passivi si sommano); autorizzazione OAuth2; invio SdI/conservazione.

---

### 2. Passepartout Mexal *(ecosistema Passcom)* — **OTTIMO PER PMI VIA COMMERCIALISTA**
- **Versioni & Moduli di Integrazione (prezzi verificati su PassStore):**
  - *Mexal* (On-Premise / Cloud, modulare via concessionari).
  - **PassApp "Mexal Bridge":** **25 €/anno** (Basic: anagrafiche) – **65 €/anno** (Premium: listini + creazione documenti via CSV/TXT).
  - **PassApp "Import/Export Articoli e/o Documenti Csv/Excel":** **199 €/anno (IVA incl.)** — importa massivamente articoli nuovi, listini, lotti e documenti di magazzino da `.xlsx`/`.csv`.
  - *WebAPI REST JSON* e *Sprix/PassBuilder*: esistenti ma a pagamento/tramite partner.
- **Formati & Regole Ufficiali:**
  - Tracciati CSV/ASCII con **separatore `;`** e **virgola `,` per i decimali** (`mote_SiglaAzienda.csv` testate + `mori_SiglaAzienda.csv` righe; causale Bolla Fornitore standard = **`BF`**; anagrafica articoli supporta nativamente fino a 3 **Alias/Codici fornitore**).
- **Articoli mancanti:** nativamente richiesti (o articoli tipo `S` spesa / `D` descrittivo che non movimentano giacenza), ma con le PassApp da 65–199 €/a si importa prima il CSV nuovi articoli e poi il CSV documenti `BF`.
- **Documentazione:** `https://www.passepartout.net` (PassStore) · Manuali tecnici area riservata `https://www.edupass.it`.
- **A carico utente:** licenza Mexal + PassApp (65–199 €/a) + prima mappatura causale `BF`/magazzino.

---

### 3. Zucchetti Mago4 / Mago Cloud + **Perfetto (Antos)** — **1 MOTORE PER 2 LEADER**
- **Scoperta chiave:** **Perfetto4 / Perfetto Cloud** (il gestionale verticale n°1 degli impiantisti elettrici/idraulici in Italia, >400 aziende medio-grandi, `https://www.myperfetto.it`) **gira nativamente sopra Zucchetti Mago4** (`https://www.mago.cloud`)!
- **Versioni/Moduli:**
  - *Mago4:* Entry, Standard/Professional, Enterprise (moduli *Mago Service Hub / MagoAPI*, *MagicLink / XGate / TaskBuilder* su preventivo).
  - *Perfetto:* Standard, ERP, Cloud (fascia 2.000–6.000+ €/anno, include già listini METEL, commesse/cantieri, app rapportini).
- **Canali Ufficiali:**
  - **MagoAPI / Mago Service Hub (REST/JSON):** espone `/api/erppurchases/importpurchasedoc` (bolle di carico acquisto) + anagrafiche articoli.
  - **TaskBuilder / MagicLink (XML + Watch Folder):** importazione batch schedulata da cartella condivisa (articoli, listini, DDT carico con campo **Commessa/Cantiere** per Perfetto!).
- **Articoli mancanti:** vincolo relazionale rigido (`MA_Artic`): occorre pre-creare l'articolo via API/XML oppure usare codice jolly (`VARIE`).
- **Ruolo nostro su Perfetto:** non sostituiamo Perfetto, ma gli forniamo l'acquisizione AI ultra-precisa per tutti i **DDT PDF/scansionati di fornitori non-EDI** (ferramenta, edili, grossisti minori), consegnando file XML/Excel già completi di **codice commessa/cantiere**!
- **A carico utente:** moduli *MSH / TaskBuilder* e mappatura causali/depositi col partner Zucchetti/Antos.

---

### 4. TeamSystem Enterprise / Alyante *(e TS Fatturazione Cloud)*
- **Due mondi separati:**
  - *TS Fatturazione / Contabilità in Cloud:* *Starter* (~612 €/a: no magazzino/DDT acquisto); *Premium/Enterprise* (~1.224–1.728 €/a: include magazzino e ciclo passivo).
  - *TS Enterprise / Alyante / Gamma (PMI strutturate):* Web API REST richiedono licenza dedicata a pagamento (**`TE-4520`**) + ticket partner (endpoint `codartMg66`, `IEImportWH` con `CodLayout`, DDT `codDocumMg36 = "C-DDT"`).
- **Strada pratica senza pagare API:** tracciati **CSV / Excel** conformi a `CodLayout` (o Hot Folder locale): date rigorosamente `gg/mm/aaaa`, decimali con **virgola `,`**, P.IVA 11 cifre senza `IT`, testata ripetuta o record tipizzati.
- **Articoli mancanti:** rigido (`codartMg66` deve esistere prima → file separato nuovi articoli).
- **A carico utente:** configurazione `CodLayout` / deposito `codDep` col partner TeamSystem (o licenza `TE-4520`).

---

### 5. Zucchetti Ad Hoc Revolution / Infinity & Wolters Kluwer Arca Evolution
- **Zucchetti Ad Hoc Revolution / Infinity (`zucchetti.it`):** modulo nativo ***Import Dati*** importa articoli, listini e DDT da tracciati **ASCII / CSV / XML** configurabili o Hot Folder; articoli nuovi vanno pre-creati (vincolo rigido). API solo via partner. *(Nota: nella fascia micro esiste **Tieni il Conto PRO**, che supporta Excel articoli ma non API aperte per DDT passivi.)*
- **Wolters Kluwer Arca Evolution (`wolterskluwer.com`):** moduli a pagamento ***Doc2Arca*** (XML gerarchico `DOTes`/`DORig` da cartella monitorata — consigliato rispetto al CSV) o ***Arca Connect*** (API REST con API Key); non crea automaticamente articoli mancanti (supporta tabelle alias/transcodifica). **Divieto assoluto** di scrivere direttamente su SQL Server (salterebbe le stored procedure interne `asp_do_begin`/`asp_do_end`).

---

### 6. Confine Fascia Bassa: Fattura24 & Aruba Fatturazione
- **Fattura24 (`fattura24.com`):** *Professional* (120 €/a dal 2026: no magazzino/API); *Business* (192 €/a: magazzino + API v0.3). **Scoperta importante:** le API v0.3 (`SaveDocument`) supportano **SOLO ciclo attivo** (`I`, `FE`, `R`, `C`, `N`, `19`) — **nessun supporto API per DDT né documenti passivi!** Import file solo **Excel Prodotti**.
- **Aruba Fatturazione (`pec.it` / `fatturazioneelettronica.aruba.it/apidoc/`):** Base 29,90 €/a + Modulo Documenti 19,90 €/a. **NON ha gestione magazzino**; le API (solo Premium) coprono **esclusivamente XML FatturaPA SdI**. Import file solo **CSV/Excel Prodotti**.
- **Conclusione:** per Aruba e Fattura24 **non ha senso un connettore DDT** — al massimo offriamo un export Excel Prodotti; per i loro clienti *Archivio Documenti Pro* copre proprio il controllo DDT/prezzi/riconciliazione che il loro gestionale non ha!

---

## 1.3 Benchmark: Come si Integrano i Software di Terze Parti Esistenti

| Competitor / Integratore | Tecnica Reale Usata con gli ERP Italiani | Conferma per la Nostra Strategia |
| :--- | :--- | :--- |
| **BolleFlow** (`bolleflow.it`) | **ZERO scrittura su DB proprietari!** Genera **file CSV / XML** modellati sui tracciati nativi di Danea, TeamSystem, Zucchetti, Mexal, Arca + deposito opzionale su **cartella sincronizzata / Hot Folder**. | Conferma che l'approccio **file tracciati puliti + Hot Folder** scala subito senza diventare partner certificati di 6 ERP diversi. |
| **Locrai** (`locrai.com`) | **Ibrido:** API REST dirette dove aperte (**Fatture in Cloud**); tracciati **CSV/Excel/XML** verso ERP on-premise (**TeamSystem, Zucchetti, Mexal**). | Conferma esattamente il nostro **modello a 2 binari** (API per cloud aperti + File standard per desktop/ERP). |
| **bindCommerce** (`bindcommerce.com`) | API su Fatture in Cloud; XML/HTTP su Danea; connettori WebService/XML via partner sugli ERP maggiori. | Conferma che gli ERP strutturati richiedono sempre configurazione/moduli a carico del cliente/partner. |

---

## 1.4 Tabella Comparativa ERP Italiani (Matrice Integrabilità)

| Gestionale | Piano Minimo Magazzino / DDT | API Pubbliche Aperte? | Crea Articoli + DDT via API? | Import File Ufficiale (Articoli) | Import File Ufficiale (DDT Carico) | Priorità & Strategia |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| **Danea Easyfatt** | **Professional** / Enterprise One | Solo HTTP/XML e-comm (`Prodotti.xsd`) | No (via file XML) | Excel `.xlsx` / METEL | **`Easyfatt-XML` (`<H>`/`<D>`)** | **#1 (Ondata 1 — già disegnato in `MOD-05`)** |
| **Fatture in Cloud** | **Premium** (300 €/a) | **SÌ (REST v2 gratis)** | **SÌ (entrambi!)** | Excel/CSV (≤500 righe) | **Solo API v2 (`passive_delivery_note`)** | **#2 (Ondata 1 — 100% self-service!)** |
| **Passepartout Mexal** | Base + **PassApp** (65–199 €/a) | Solo a pagam./partner | Sì (a pagamento) | CSV (`;`, `,`) / Excel | **CSV (`mote`/`mori` tipo `BF`)** | **#3 (Ondata 2 — doppio CSV standard)** |
| **Zucchetti Mago4 + Perfetto** | Professional + MSH/TaskBuilder | Licenza partner (`MagoAPI`) | Sì (`importpurchasedoc`) | Excel / XML / METEL | **XML Watch Folder** (+ Commessa) | **#4 (Ondata 2 — 1 profilo copre entrambi)** |
| **TS Enterprise / Ad Hoc / Arca** | Moduli dedicati (`CodLayout` / *Import Dati* / *Doc2Arca*) | Licenze extra + partner | Sì (con licenza) | Excel / CSV / XML | **Preset CSV/XML configurabile** | **#5 (Ondata 3 — preset configurabile)** |
| **Fattura24 / Aruba** | Business (F24) / N/A (Aruba) | Solo ciclo attivo / SdI | **NO** | Excel/CSV Prodotti | **Nessuno** | **Solo export Excel articoli** |

---

# PARTE 2 — Grossisti Italiani: Export Strutturati a Costo `0 €`, Portali & Template

## 2.1 Scoperta Chiave: Molti Big Forniscono Già DDT Digitali Strutturati GRATIS!

Prima ancora di spendere 1 centesimo in Gemini Flash o inseguire i layout PDF, la ricerca ha rivelato che **quasi tutti i principali grossisti elettrici e ITS italiani mettono a disposizione dei clienti file DDT strutturati (`.TXT`, `.CSV`, `.DD0`, `.ANG`) a costo `0 €`**, senza bisogno di pagare abbonamenti EDI/VAN — esattamente i file che i gestionali storici di settore (*Planet Premium*, *Edison*) importano da anni!

### Tabella Operativa per Grossista (2025/2026)

| Grossista | Settore / Gruppo | Portale / Tool Gratuito | Export DDT Strutturato (Costo `0 €`) | Come entra in *Archivio Documenti Pro* | Note Tecniche Chiave |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Sacchi** | Elettrico *(Gr. Sonepar)* | `sacchi.it` + **DOQ System** *(client Windows gratis!)* + Smart Joint | **SÌ: `.TXT` / `.CSV`** (portale, email o scarico automatico periodico) | **Watch Folder** (via DOQ System ogni *X* min!) + Email | DOQ System permette di scegliere la codifica articolo (Sacchi, produttore o METEL) |
| **Marchiol** | Elettrico *(Indip.)* | `marchiol.com` | **SÌ: `.DD0`** *(specifica tecnica **PUBBLICA** ufficiale!)* | Upload / Watch Folder | Specifica pubblica con flag `'M'` (moltiplicatore) vs `'D'` (decimali), codice marchio METEL, segno in coda e **regola RAEE/ECOBAT unitari** |
| **MEF** | Elettrico *(Gr. Würth / W.EG.)* | **MEF Portal** + **DocSync / DoqSystem** | **SÌ: `.CSV`** (coppia `T*.csv` testata + `R*.csv` righe) | **Watch Folder** (via DocSync) / Upload | Supporta anche EDI/METEL e export Excel ordini |
| **Comoli Ferrari** | Elettrico *(Indip.)* | **Web.up** (`webup.comoliferrari.it`) | **SÌ: `.TXT`** (*"Estrazione bolle"* per periodo, inviato via email) | **Email** / Upload | Listini METEL scaricabili + preventivi Excel |
| **Rexel Italia** | Elettrico *(Gr. Rexel)* | `rexel.it` | **SÌ: `.CSV`** (download da Area Personale / Storico DDT) | Upload / Watch Folder | Supporta anche METEL CloudEDI / DESADV |
| **Sonepar Italia** | Elettrico *(Leader IT)* | `sonepar.it` / App | **SÌ: `.TXT`** via email *(su attivazione referente commerciale)*; PDF su web | **Email** / Upload PDF | Controlla anche Sacchi ed Elettroveneta; supporta EDI/PunchOut/API |
| **Barcella** | Elettrico + ITS *(Indip.)* | `barcella.it` | **SÌ: `.TXT`** via email su richiesta (`DT*.txt`) | **Email** | Supporta listini/EDI METEL |
| **Elettroveneta** | Elettrico *(Gr. Sonepar)* | `elettroveneta.it` / `sistemae.it` | **SÌ: `.TXT`** (portale `sistemae.it`) + Excel/CSV contabili | Upload / Email | Integrata nel network Sonepar |
| **Cambielli** | ITS *(Indip.)* | **MyClub** (`cambielli.it`) | **SÌ: `.ANG`** via email (**standard ANGAISA!**) + PDF real-time firmati | **Email** (`.ANG`) / PDF | Un solo parser `.ANG` apre tutta la filiera ITS ANGAISA! |
| **Idrocentro** | ITS *(Indip.)* | `app.idrocentro.com` | Su abilitazione B2B (`areaclienti@idrocentro.com`) | PDF / Email / CSV su abilitazione | Standard di filiera ANGAISA / IdroLAB / DomusPartes |
| **Würth Italia** | Ferramenta *(Gr. Würth)* | Würth Online-Shop (`wuerth.it`) | PDF DDT su web; CSV/Excel per report acquisti & **centri di costo**; DDT via EDI | PDF + FatturaPA XML *(o EDI per grandi volumi)* | **Attenzione viteria:** uso massiccio di moltiplicatori **`/100` e `/1000`**! |
| **Hilti Italia** | Fissaggi / Cantiere | Hilti Online (`hilti.it`) | PDF DDT su web; E-Catalog prezzi netti CSV/Excel; DDT via EDI/cXML | PDF + FatturaPA XML *(o EDI)* | Molto forte su tracciamento cantieri/flotta |

*(Nota su **FME**: non è un gruppo societario ma la Federazione Nazionale Grossisti Materiale Elettrico, ~85% del mercato.)*

---

## 2.2 Standard Comuni di Filiera & Aspetti Legali sui Template

1. **Standard Pubblici a Costo `0 €`:**
   - **FatturaPA XML / P7M** *(priorità assoluta — `v0.2.0`)*: contiene `<CodiceArticolo>` multipli (fornitore, METEL, EAN) e blocchi `<DatiDDT>` (`NumeroDDT`, `DataDDT`, `RiferimentoNumeroLinea`) perfetti per chiudere le fatture differite `TD24`.
   - **ANGAISA `.ANG`** (filiera idrotermosanitaria) e **Marchiol `.DD0`** (specifica pubblica): file testo a posizioni fisse facilissimi da parsare a costo `0 €`.
   - **PEPPOL BIS Despatch Advice (XML UBL, AgID):** schema pubblico europeo, utile in prospettiva 2026–2028 (*ViDA / eFTI*).
2. **Template PDF Originali & Copyright (L. 633/1941 & Dir. UE 2009/24/CE):**
   - Quasi nessun grossista pubblica PDF campione sul web aperto (le aree clienti sono chiuse), **MA il layout tabellare di un DDT/fattura NON è protetto da copyright** perché risponde a requisiti fiscali/funzionali (DPR 472/1996).
   - **Cosa è 100% lecito:** creare parser/template di colonne (protetti in RAM in distribuzione commerciale, `COM-13`) e parsare in *clean room* i file `.TXT`/`.CSV`/`.DD0`/`.ANG` legittimamente scaricati dall'utente dal proprio portale.
   - **Cosa NON fare mai:** includere loghi dei grossisti nel programma, conservare PDF reali di terzi nel codice/installer, o fare *scraping* automatico delle aree clienti (viola i Termini di Servizio — usare sempre file scaricati dall'utente, email o client ufficiali come Sacchi DOQ / MEF DocSync → Watch Folder).

### Architettura di Ingresso Consigliata a 3 Livelli a Cascata
```mermaid
flowchart TD
    A["File in Ingresso (Upload / Watch Folder / Email)"] --> B{"Livello 0: File Strutturato?<br/>(FatturaPA XML/P7M, .DD0, .ANG, CSV/TXT Grossisti)"}
    B -- "SI (Costo 0 EUR, 100% esatto)" --> E["Motore Deterministico & Guardie Contabili"]
    B -- "NO (PDF)" --> C{"Livello 1: PDF Nativo<br/>con Parser/Template Locale?"}
    C -- "SI (Costo 0 EUR)" --> E
    C -- "NO (Scansione / Nuovo Layout)" --> D["Livello 2: Scrematura Pillow + Gemini Flash/Pro"]
    D --> E
```

---

# PARTE 3 — METEL S.r.l. & ETIM: Abbonamenti, Automazione, Tracciati e Valore Pratico

## 3.1 Abbonamenti, Costi Reali e Regole Legali (BYO vs Software House)

| Modalità | A chi è rivolta | Costo Reale (2025/2026) | Cosa permette di fare | Regola Legale |
| :--- | :--- | :--- | :--- | :--- |
| **Download gratuito per produttore** | Singolo installatore / azienda | **`0 €`** | Scaricare i singoli listini `.TXT`/`.ZIP` dalle aree riservate (BTicino, Vimar, Gewiss, ABB, Schneider, Finder...) + **MetelApp** gratuita | Uso interno del cliente |
| **Portale Listini Pubblici + Client METEL** | Aziende / Installatori con P.IVA (`metel.it`) | **Da `240,00 €/anno` IVA inclusa** *(~196,72 € + IVA)* | **Scarico massivo automatico** di tutti i listini pubblici certificati e relativi aggiornamenti sul PC locale | Uso interno del cliente — **perfetto col nostro modello BYO-Subscription + Watch Folder!** |
| **Metel Data Pool (MDP) + BIOM** | Aziende strutturate / Grossisti | Su preventivo | Scambio automatico listini pubblici e **privati/netti** via FTP, SFTP, HTTPS, AS2, Web Service, Email | Previa autorizzazione fornitore-cliente |
| **Software House Partner + MOP API** | Produttori software (`commerciale@metel.it`) | Su trattativa diretta | Accesso massivo **MOP (Metel One Place) API REST** su >4 milioni di articoli certificati + certificazione conformità `021`/`022` | Contratto Partner METEL obbligatorio prima di integrare API MOP |
| **Dizionario ETIM Italia** | Chiunque (`etim-italy.org` / `etimapi.etim-international.com`) | **`0 €` (gratuito!)** | Download completo tabelle classi `EC00xxxx` + descrizioni italiane + sinonimi (Excel/CSV/XML IXF o REST API OAuth2) | Utilizzabile liberamente per decodificare le classi ETIM |

> [!CAUTION]
> **Divieto di ridistribuzione autonoma dei listini:** le Condizioni Generali METEL vietano a un software terzo di ridistribuire i listini dei produttori senza convenzione ufficiale.
> **La soluzione 100% legale e a costo `0 €` per noi in Fase 1:** **Archivio Documenti Pro NON include né rivende listini METEL** — include invece il **parser standard locale**. Il cliente carica i listini scaricati dai propri fornitori oppure installa il **Client METEL** a proprio nome (240 €/a IVA incl.) puntandone la cartella di download sulla nostra **Watch Folder** (`v0.2.0`): aggiornamento **100% automatico e 100% legale**! In Fase 2 (a volumi maturi) si potrà stipulare la convenzione Software House Partner per integrare **MOP API**.

---

## 3.2 Specifiche Tecniche dei Tracciati METEL (`020`, `021`, `022`) e ETIM xChange

1. **Versione `020` (storica):** file testo `.TXT` a posizioni fisse da **177 caratteri** + `CRLF`.
2. **Versione `021` (standard consolidato con ETIM):** estensione retrocompatibile da **233 caratteri** + `CRLF` (pos. `1–177` identiche alla `020`, pos. `178–233` = Electrocod, **Classe ETIM**, Barcode esteso).
3. **Versione `022` (rilasciata a giugno 2025 — la più recente!):**
   - Estende lo standard oltre l'elettrico (**idrotermosanitario, ferramenta** e altre filiere);
   - Introduce **`METCOD`** (codice univoco max 16 caratteri per risolvere codici produttore lunghi o con caratteri speciali), campi ampliati (descrizioni, prezzi/decimali, barcode) e **Targa di Certificazione** automatica METEL;
   - Coesiste progressivamente con `020`/`021` *(specifiche posizionali millimetriche della `022` riservate in Area Riservata `metel.it`)*.
4. **ETIM xChange v2.0 (novembre 2025):** il vecchio **BMEcat 5.0 XML è congelato**; il nuovo standard globale di dati tecnici/immagini/sostenibilità è **ETIM xChange (JSON)** con JSON Schema nativo.

### Mappa Esatta dei Campi Chiave del Tracciato Listino METEL `021` (233 caratteri)
*(Riga 1 = Testata `LISTINO METEL` con Sigla Produttore pos. 21–23, P.IVA 24–34, Decorrenza 41–48, Data variazione 49–56, Versione 126–128 `"020"`/`"021"`. Righe 2..N = Articoli:)*

| Campo Chiave | Posizione (1-based) | Lungh. | Valore per *Archivio Documenti Pro* |
| :--- | :---: | :---: | :--- |
| **Sigla Marchio** | `1–3` | 3 | Es. `BTI`, `VIM`, `GEW`, `ABB` (**i primi 3 caratteri del codice `FFF AAAAAAAA`!**) |
| **Codice Prodotto Produttore** | `4–19` | 16 | Unito alla Sigla Marchio normalizza qualsiasi codice con/senza spazio! |
| **Codice EAN-13** | `20–32` | 13 | Matching universale multi-fornitore |
| **Descrizione Prodotto** | `33–75` | 43 | Descrizione pulita ufficiale |
| **Q.tà Cartone / Multiplo / Min / Max** | `76–96` | 21 | Controllo confezioni e imballi |
| **Prezzo Grossista / Pubblico** | `98–119` | 11 + 11 | 2 decimali impliciti (`/100`) → **base per calcolare lo sconto reale del grossista!** |
| **Moltiplicatore Prezzo** | `120–125` | 6 | `000001`, `000010`, `000100`, `001000` → **Prezzo unitario = `Prezzo / Moltiplicatore`** (scudo extra sulla Regola 1!) |
| **Valuta & Unità di Misura** | `126–131` | 3 + 3 | `EUR` + UN/ECE (`PCE`, `MTG`/`MTR`, `KGM`) |
| **Stato Prodotto** | `133` | 1 | `1`=Nuovo, `2`=Esaurimento, `3`=Gestito, `6`=Su richiesta, `9`=Obsoleto *(allerta automatica su articoli fuori produzione!)* |
| **Famiglia di Sconto (`FSC`)** | `142–159` | 18 | Legata a `xxxFSC.TXT`: rileva se il grossista ha applicato uno sconto sbagliato! |
| **Famiglia Statistica (`FST`)** | `160–177` | 18 | Legata a `xxxFST.TXT` (usata anche dall'import METEL nativo di Danea!) |
| **Classe ETIM** *(estensione `021`)* | `188–197` | 10 | Es. `EC000042` → incrociata col dizionario ETIM Italia **categorizza in automatico qualsiasi articolo per Danea!** |

---

## 3.3 Librerie Python vs Parser Proprietario

- **Esito ricerca PyPI / GitHub:** **non esiste alcuna libreria Python open source matura** per parsare i listini METEL `020`/`021`/`022`.
- **Ottima notizia tecnica:** essendo un file a posizioni fisse, un **parser Python puro (`stdlib` 100%, zero dipendenze esterne, zero rischi licenze GPL)** richiede appena **~150–200 righe di codice**, legge **100.000 articoli in ~0,3 secondi** in streaming, è facile da testare al 100% ed è progettato a *version adapter* (`020`, `021`, pronto per agganciare `022`).

---

## 3.4 Come METEL Potenzia *Archivio Documenti Pro* + *Ponte Danea* (`MOD-05`)

1. **Riconoscimento Codici `FFF AAAAAAAA` → `FFFAAAAAAAA` (risolve il tuo caso esatto!):** METEL separa strutturalmente `Sigla Marchio (3 char)` + `Codice Prodotto (16 char)` → il nostro motore unifica al 100% Comoli, Sonepar, Sacchi, Marchiol e il tuo catalogo Danea senza doppioni!
2. **Doppia Blindatura sui Moltiplicatori (`/100`, `/1000`):** se un DDT scansionato viene letto con `moltiplicatore = 1.0` ma il listino METEL dice `001000`, scatta subito la guardia anti-errore `1000x`!
3. **Categorizzazione Automatica Superiore per Danea Easyfatt:** Danea importa nativamente i listini METEL usando `xxxFST.TXT` (ma ogni marca ha categorie diverse); noi possiamo usare la **Classe ETIM (`EC00xxxx`) + tabella ETIM Italia gratuita** per proporre **Categorie e Sottocategorie uniformi in italiano** su tutte le marche prima dell'export Excel verso Danea!
4. **Radar Rincari "Vero vs Nascosto":** confrontando il prezzo netto del DDT/Fattura con lo storico listino METEL + `Famiglia di Sconto`, il software ti dice subito: *"Il listino BTicino è fermo, ma questo grossista ti ha alzato il prezzo netto del +8%!"*.
5. **Allerta Articoli Obsoleti / In Esaurimento:** avviso automatico in preventivi/ordini quando un articolo ricorrente passa a stato `2` o `9`.

---

# PARTE 4 — Raccomandazione Operativa & Prossimi Passi Consigliati

Per non rallentare la nostra **Tabella di Marcia Beta (3–4 mesi)** ma cogliere subito il massimo valore da questa ricerca:

1. **In `v0.2.0` (Subito — Tappa 1):**
   - Costruiamo bene **FatturaPA XML/P7M** + **Watch Folder** + **Email/PEC**: queste 3 fondamenta aprono la porta *automaticamente* sia al **Client METEL** (Watch Folder), sia a **Sacchi DOQ / MEF DocSync** (Watch Folder), sia ai file DDT **Comoli / Sonepar / Barcella / Cambielli** (Email)!
2. **In `v0.3.0` + `MOD-05` (Tappa 2):**
   - **Ponte Danea Easyfatt** + **Parser Listino METEL `020`/`021` (~180 righe Python puro) + Dizionario ETIM Italia gratuito** (modello BYO-File / Client METEL via Watch Folder: 0 costi di partnership, 100% legale!) + primi 1–2 parser DDT strutturati a costo `0 €` (es. **Comoli `.TXT`** sul tuo file reale + **Marchiol `.DD0`**).
3. **Subito dopo la Beta (per `v1.0.0` Commerciale):**
   - **Connettore #2: Fatture in Cloud API REST v2** (copre >600.000 P.IVA in modalità 100% self-service!);
   - **Connettori #3 e #4:** doppio CSV **Passepartout Mexal** + profilo XML/Excel **Zucchetti Mago4 / Perfetto (Antos)** con campo Commessa;
   - Valutazione convenzione **Software House Partner METEL (MOP API + specifiche `022`)** una volta superati i primi clienti paganti.

---

## Fonti Ufficiali Principali Verificate (2025/2026)
- **Fatture in Cloud:** `https://developers.fattureincloud.it` · `https://github.com/fattureincloud/openapi-fattureincloud` · `https://www.fattureincloud.it/prezzi/`
- **TeamSystem / Danea:** `https://www.teamsystem.com` · `https://www.danea.it`
- **Zucchetti / Mago4 / Perfetto:** `https://www.zucchetti.it` · `https://www.mago.cloud` · `https://www.myperfetto.it`
- **Passepartout Mexal:** `https://www.passepartout.net` · `https://www.edupass.it`
- **Wolters Kluwer Arca / Fattura24 / Aruba:** `https://www.wolterskluwer.com/it-it/solutions/arca-evolution` · `https://www.fattura24.com` · `https://fatturazioneelettronica.aruba.it/apidoc/`
- **Grossisti & Filiera:** `comoliferrari.it`, `sacchi.it` (*DOQ System*), `marchiol.com` (*spec `.DD0`*), `mefsrl.com`, `rexel.it`, `sonepar.it`, `barcella.it`, `elettroveneta.it`, `cambielli.it`, `idrocentro.com`, `wuerth.it`, `hilti.it`, `angaisa.it`, `agid.gov.it` (*PEPPOL*)
- **METEL & ETIM:** `https://www.metel.it` · `https://listinipubblici.metel.it` · `https://www.etim-italy.org` · `https://www.etim-international.com` · `https://etimapi.etim-international.com/`
