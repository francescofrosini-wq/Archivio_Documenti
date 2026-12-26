# Studio di Mercato, Prezzi, Costi e Strategia — Archivio Documenti Pro (Italia / UE)

> **Obiettivo dello studio:** valutare in modo concreto e onesto come posizionare **Archivio Documenti Pro** (e i suoi futuri moduli agganciati) sul mercato attuale Italia/UE, con dati reali su concorrenti, prezzi, costi di gestione, ritorno sull'investimento (ROI) e difese contro la futura concorrenza AI.
> *(Documento interno strategico: non entra mai nell'installer distribuito ai clienti.)*

---

## 1. Quanto è grande il mercato? (Numeri reali)

Il nostro target iniziale naturale — **aziende che ricevono molti DDT cartacei/PDF dai grossisti, gestiscono cantieri/materiali e verificano fatture** — è enorme e oggi ancora sommerso dal data entry manuale:

- **Solo impiantisti elettrici in Italia** *(ATECO 43.21)*: **~66.000 imprese** (>250.000 addetti).
- **Solo impiantisti idraulici / termoidraulici / HVAC in Italia** *(ATECO 43.22)*: **~62.000 imprese** (>200.000 addetti).
- **Totale nicchia impiantisti in Italia:** **~128.000 imprese** (che diventano **>300.000 PMI** allargando a piccole imprese edili, serramentisti, officine, manutentori industriali — e **oltre 1,5 milioni** nell'Unione Europea).

> **La buona notizia matematica:** per costruire un business molto redditizio **non serve conquistare il 10% del mercato**. Già solo lo **0,2% degli impiantisti italiani** equivale a **~250 clienti paganti**!

---

## 2. Mappa dei Concorrenti Reali e dei Loro Prezzi

Oggi il mercato è spaccato in **3 blocchi** — e proprio tra questi 3 blocchi si apre il nostro spazio migliore:

| Categoria | Esempi reali | Prezzi pubblici di mercato (IVA escl.) | Punti di forza | Dove sono deboli (il nostro spazio!) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Gestionali base & fatturazione** | **Aruba**, **Fattura24**, **Fatture in Cloud**, **Danea Easyfatt** | `30 €` – `456 €/anno` *(Danea Pro ~180–216 €/anno; Danea Cloud ~420–456 €/anno; Fatture in Cloud ~168–300 €/anno)* | Economici, popolarissimi, ottimi per fatturazione SdI e contabilità base | **Non leggono DDT scansionati complessi** con AI, non gestiscono bobine/moltiplicatori `/1000`, non fanno controllo riga-per-riga DDT ↔ Fattura con squadrature `0,05 €` |
| **2. ERP verticali per impiantisti** | **Perfetto (Antos)**, gestionali cantieri verticali | `49 €` – `169 €/mese` (`600 €` – `2.000+ €/anno`) + attivazione/formazione (`1.000–3.000 €`) | Molto completi su commesse, listini METEL, magazzino complesso | **Costosi, rigidi e lunghi da imparare**; spesso sovradimensionati per ditte da 2–20 persone; raramente hanno una pipeline AI scremata per plichi scansionati |
| **3. Piattaforme AI OCR / IDP** | **BolleFlow**, **Locrai**, **Dext**, **Datamolino**, **Klippa**, **Rossum** | **Datamolino/Dext:** `10–32 €/mese` (`~0,10–0,17 €/doc`)<br>**Klippa:** `95–275 €/mese` (`~0,10–0,28 €/doc`)<br>**Rossum:** `~16.500 €/anno` | Buona estrazione generica su fatture standard | **100% cloud obbligatorio** (dati sui loro server), cari a documento, **non conoscono le trappole dei DDT italiani** (bobine, divisori `/1000`, DDT ciechi, fornitori elettrici) e non gestiscono cantieri/listini |

### Il nostro posizionamento vincente ("La Fascia d'Oro")

```mermaid
flowchart LR
    A["Gestionali Base<br/>(180-450 €/anno)<br/>Niente AI DDT / Controllo"] --> B["LA NOSTRA FASCIA D'ORO<br/>Archivio Documenti Pro<br/>(290-790 €/anno)<br/>AI DDT + Regole Esatte + Local-First"]
    B --> C["ERP Verticali & IDP Enterprise<br/>(1.500-16.500 €/anno)<br/>Complessi, cari, solo Cloud"]
```

**Messaggio commerciale chiarissimo per un titolare/impiegata:**
> *"Smetti di trascrivere a mano i DDT dei fornitori e di pagare fatture con errori o prezzi aumentati di nascosto. Installi sul tuo PC in 5 minuti, i dati restano tuoi, si ripaga nel primo mese risparmiando 10 ore a settimana."*

---

## 3. Tipologie di Vendita e Listino Consigliato

Nel 2026 vendere un software **solo "una tantum a vita"** è quasi sempre una trappola finanziaria: continui a pagare aggiornamenti, certificati, compatibilità Windows, API Gemini che evolvono e assistenza clienti, senza incassare più nulla dai vecchi clienti.

### Modello di vendita consigliato: **Abbonamento Annuale (con opzione Mensile) + Moduli + Avvio Rapido**

| Piano / Pacchetto | Cosa include | Prezzo suggerito (IVA escl.) | Target ideale |
| :--- | :--- | :---: | :--- |
| **Base — Archivio & Verifica DDT** | 1–2 PC con Sync cloud del cliente, ingresso PDF/scansioni/XML/Email, regole contabili, template fornitori, export Excel/CSV/Danea | **`29 €/mese`** o **`290 €/anno`** *(~0,80 €/giorno)* | Artigiani e micro-imprese (1–3 persone) |
| **Pro — Impianti, Bobine & Cantieri** *(Best-Seller)* | Tutto il Base **+** Riconciliazione completa DDT↔Fatture, Storico Prezzi & avviso aumenti, Tracciabilità Bobine, Gestione Cantieri/Commesse, Confronto Offerte/Listini | **`59 €/mese`** o **`590 €/anno`** *(~1,60 €/giorno)* | Impiantisti e PMI strutturate (3–15 persone) |
| **Azienda — Multi-Utente Server** *(futura edizione PostgreSQL)* | 3–10 postazioni simultanee in rete locale/server, supporto prioritario, fino a 20 template personalizzati inclusi | **`129 €/mese`** o **`1.290 €/anno`** | Aziende strutturate (15–50 persone) |
| **Extra: Pacchetto Avvio Rapido** *(una tantum)* | Installazione assistita sui 2 PC + configurazione Sync + creazione dei primi **10 template dei loro fornitori reali** + 1 ora di formazione video | **`290 € – 490 €`** *(una tantum)* | Quasi tutti i clienti PMI lo comprano volentieri — **copre subito il costo di acquisizione!** |

### Questione chiave: **Chi paga le chiamate AI Gemini?** (2 opzioni da offrire!)
Con i prezzi ufficiali attuali di **Gemini 2.5 Flash** (*0,30 USD / 1M token input; 2,50 USD / 1M token output*):
- 1 DDT medio di 2 pagine costa **~0,003 €** (e anche con margine prudenziale 3× tra retry e secondi passaggi resta sotto **`0,01 €` a documento**!).
- Le **FatturaPA XML/P7M** costano **`0,00 €`** (100% locali).
- Quindi per un cliente medio da **3.000 DDT/anno**, il costo AI reale è appena **15 € – 35 € l'anno**!

Hai **2 modalità** (che puoi offrire entrambe!):
1. **Modalità BYOK ("Chiave del Cliente") — perfetta per partire subito (`v1.0`):** il cliente inserisce la propria API Key Gemini gratuita/pay-as-you-go (spende ~20 €/anno direttamente a Google). **Vantaggio per te:** zero rischio di sforamenti, margine software del ~95%, zero server proxy da mantenere 24/7!
2. **Modalità "Chiavi in Mano" *(opzionale per i meno tecnici, es. +10–15 €/mese)*:** includi un pacchetto mensile di documenti tramite un tuo piccolo gateway API, evitando al cliente di aprire Google AI Studio. Con un costo reale di 2–3 €/mese a cliente, ci guadagni ancora un margine altissimo.

---

## 4. Costi Reali di Avvio, Gestione e Mantenimento

### A. Costi fissi annui (struttura snella "Bootstrap", senza uffici né dipendenti all'inizio)

| Voce di costo | Stima Anno 1 (Avvio) | Stima Annua a Regime (Mantenimento) | Note pratiche |
| :--- | :---: | :---: | :--- |
| **Firma digitale codice Windows** *(Code Signing per evitare avvisi rossi SmartScreen)* | `150 € – 400 €` | `150 € – 400 €` | Es. Microsoft Artifact Signing (~120 €/anno) oppure Certum OV Cloud (~210 €/anno) / EV (~380 €/anno) |
| **Sito web, landing, dominio, email, hosting download/licenze** | `300 € – 800 €` | `250 € – 400 €` | Sito leggero + pagina prova gratuita 14 giorni + serverino licenze |
| **Assicurazione RC Professionale IT** *(Tech E&O)* | `250 € – 450 €` | `300 € – 1.200 €` | Sale proporzionalmente al fatturato; indispensabile vendendo software contabile/gestionale |
| **Legale (Termini d'uso B2B, Licenza, GDPR) + Commercialista** | `1.800 € – 2.800 €` | `1.200 € – 2.000 €` | La nostra architettura *Local-First* abbatte tantissimo i costi GDPR perché non conservi dati dei clienti sui tuoi server! |
| **Strumenti di lavoro & sviluppo** *(AI, Dropbox Business, RoboForm, ecc.)* | `800 € – 1.200 €` | `800 € – 1.200 €` | Già in gran parte sostenuti oggi |
| **Marketing & Acquisizione clienti** *(Google Ads di nicchia, video demo, materiale fiere/partner)* | `2.000 € – 5.000 €` | `4.000 € – 15.000 €` | Scalabile: investi solo sui canali che portano clienti |
| **TOTALE COSTI FISSI (senza stipendi/compenso tuo)** | **`~5.300 € – 10.650 €`** | **`~6.700 € – 20.200 €`** | **Soglia di ingresso bassissima** rispetto a un SaaS cloud tradizionale! |

### B. Costi variabili per ogni vendita
- **Pagamenti & IVA UE:**
  - *Solo Italia / B2B fattura elettronica:* Stripe / bonifico bancario (**`0% – 2,5%`**).
  - *Vendita automatica in tutta l'Unione Europea senza aprire posizioni IVA estere:* **Paddle** *(Merchant of Record — gestisce fatture, IVA UE e Reverse Charge B2B al posto tuo)* costa **`5% + 0,50 USD`** per transazione. *(Nota: Lemon Squeezy dopo l'acquisizione da Stripe ha chiuso le nuove iscrizioni, quindi oggi **Paddle** è il riferimento principale in UE.)*
- **Supporto clienti & manutenzione evolutiva (il costo "nascosto" più importante):**
  - Stima realistica: **2–4 ore/anno per cliente** (se curi video brevi di onboarding, guida chiara e i bottoni `📋 Copia` diagnostica che stiamo progettando!).
  - Fino a **~100–130 clienti** riesci a gestirlo tu (o con un collaboratore part-time); oltre **150–200 clienti** conviene inserire una persona dedicata a supporto/sviluppo (**~25.000–35.000 €/anno**).

---

## 5. Stime di Ritorno Investimento (ROI) e Guadagno su 36 Mesi

Ipotesi prudenti e trasparenti:
- **Ricavo medio annuo per cliente (ARPU):** **`490 €/anno`** *(mix realistico tra Piano Base 290 € e Piano Pro 590 €, più ~40% dei nuovi clienti che acquistano il Pacchetto Avvio Rapido da 350 €)*.
- **Tasso di abbandono annuo (Churn):** **`15%/anno`** *(molto realistico per software verticali "appiccicosi" dove il cliente accumula storico DDT, prezzi fornitori e cantieri)*.
- *Nota onesta:* il margine operativo indicato sotto è **al lordo delle imposte e del compenso per il tuo tempo di lavoro**.

| Scenario | Investimento Anno 1 | Anno 1 (Clienti / Ricavi / Margine op.) | Anno 2 (Clienti / Ricavi / Margine op.) | Anno 3 (Clienti / Ricavi / Margine op.) | Tempo di rientro (Break-Even) |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **1. Prudente**<br>*(Lancio graduale, passaparola + web)* | `~7.000 €` | **20 clienti**<br>Ricavi: `~12.600 €`<br>Margine: **`+5.600 €`** | **60 clienti**<br>Ricavi: `~35.000 €`<br>Margine: **`+23.000 €`** | **120 clienti**<br>Ricavi: `~68.000 €`<br>Margine: **`+48.000 €`** | **8 – 10 mesi** |
| **2. Realistico**<br>*(Nicchia impiantisti + partner/commercialisti/grossisti)* | `~13.000 €` | **45 clienti**<br>Ricavi: `~28.500 €`<br>Margine: **`+15.500 €`** | **150 clienti**<br>Ricavi: `~88.000 €`<br>Margine: **`+55.000 €`** *(con supporto part-time)* | **320 clienti**<br>Ricavi: `~185.000 €`<br>Margine: **`+110.000 €`** *(con 1 risorsa dedicata)* | **7 – 9 mesi** |
| **3. Ambizioso**<br>*(Italia + UE + Moduli Cantieri & Server PostgreSQL)* | `~28.000 €` | **80 clienti**<br>Ricavi: `~50.000 €`<br>Margine: **`+22.000 €`** | **280 clienti**<br>Ricavi: `~175.000 €`<br>Margine: **`+95.000 €`** | **650 clienti**<br>Ricavi: `~420.000 €`<br>Margine: **`+225.000 €`** *(mini team 3 persone)* | **9 – 11 mesi** |

> **La magia dell'abbonamento ricorrente (ARR):** nel mese 12 dell'Anno 1 hai incassato poco, ma **il 1° gennaio dell'Anno 2 l'85% dei clienti dell'Anno 1 rinnova automaticamente** prima ancora di acquisire un solo cliente nuovo! È così che un micro-software di nicchia supera i 100.000 € di ricavi annui senza bisogno di capitali milionari.

---

## 6. Come Battere la Concorrenza nei Prossimi 3–5 Anni ("Il Nostro Fossato")

Hai centrato il rischio numero uno: **nei prossimi 12–24 mesi usciranno decine di piccoli software che mandano un PDF a ChatGPT o Gemini.** Come fai a non farti schiacciare né dai colossi (TeamSystem/Danea/Perfetto) né dai nuovi cloni AI low-cost?

Costruendo **5 difese che i concorrenti fanno molta fatica a copiare**:

1. **L'AI generica la possono comprare tutti — la PRECISIONE DETERMINISTICA di settore no!**
   - I cloni AI generici sbagliano puntualmente su divisori `/1000`, sconti scambiati per IVA, codici collo scambiati per bobine, plichi scansionati con retro bianchi e squadrature di centesimi.
   - Noi abbiamo **regole matematiche blindate + test automatici** e una **libreria pronta di 40–60 template reali** dei grossisti italiani/UE (Comoli Ferrari, Sonepar, Sacchi, Rexel, MEF, Barcella, Würth, Hilti...). Un cliente che installa il software e vede che **al minuto 1 riconosce già perfettamente i suoi fornitori** non guarda nemmeno la concorrenza!
2. **Da "semplice lettore DDT" a "Cabina di Regia Modulare" (Effetto *Lock-In* positivo):**
   - Un cliente lascia facilmente un semplice OCR se un concorrente costa 5 € in meno.
   - **Nessun cliente lascia un software** dentro cui ha 3 anni di **storico prezzi dei fornitori** (che lo avvisa appena un fornitore gli alza il rame del 6%), la **tracciabilità delle bobine**, il **consuntivo costi dei cantieri** e la **riconciliazione automatica DDT ↔ Fatture**!
3. **"Alleato" dei gestionali esistenti, non nemico:**
   - Convincere una PMI a cambiare gestionale (Danea, TeamSystem, Zucchetti) è difficilissimo (costo di acquisizione CAC altissimo: `1.000–5.000 €`).
   - Convincerla invece a provare un software da `29–59 €/mese` che **si affianca al suo gestionale**, le toglie 10 ore/settimana di data entry DDT ed **esporta file già pronti per Danea / Commercialista / Excel** è **10 volte più facile e veloce**! Poi, una volta dentro l'azienda, il cliente attiva i tuoi moduli aggiuntivi (Cantieri, Offerte, Listini).
4. **Bandiera "Local-First & Zero Ricatto Cloud":**
   - Tantissime PMI italiane ed europee (soprattutto in Germania/Austria/Svizzera!) diffidano del cloud obbligatorio perché temono per la riservatezza dei propri prezzi d'acquisto o di perdere l'accesso ai dati se disdicono.
   - Il tuo punto di forza: *"I tuoi documenti e i tuoi prezzi restano sempre sul tuo PC in formato aperto. Anche se smetti di pagare domani, tutti i tuoi PDF ed Excel restano tuoi al 100%."*
5. **Canali di vendita furbi (CAC basso invece di bruciare soldi in pubblicità generica):**
   - **Canale #1 — Video dimostrativi reali da 90 secondi (YouTube / LinkedIn / Facebook gruppi impiantisti):** far vedere dal vivo un plico di 20 DDT Comoli/Sonepar scansionati che in 60 secondi diventano righe verificate al centesimo vale più di 1.000 parole!
   - **Canale #2 — Prova gratuita 14 giorni (o primi 30 DDT gratis):** zero rischio per il cliente, installazione in 1 clic col nostro installer firmato.
   - **Canale #3 — Partner moltiplicatori:** commercialisti con tanti clienti artigiani, associazioni di categoria (Confartigianato / CNA Impianti), rivenditori IT locali e agenti di commercio del settore elettrico/idraulico (riconoscendo loro una commissione ricorrente del 15–20% per ogni cliente portato!).

---

## 7. Tabella di Marcia Commerciale Consigliata (Senza Rischiare Capitale Inutile)

1. **Mesi 1–3 (Ora → `v0.3.0`):** usare il programma **ogni giorno nella tua azienda reale** fino a farlo diventare una macchina da guerra sui DDT scansionati, FatturaPA XML e Riconciliazione.
2. **Mesi 4–6 (`v0.4.0` → `v0.5.0` — Beta Chiusa con 5–10 aziende amiche/colleghi del settore):** farlo usare gratis per 3 mesi a 5–10 impiantisti reali in cambio di feedback spietato e di nuovi template fornitori! Qui scopri tutti i veri bug e ottieni le prime **testimonianze reali**.
3. **Mesi 7–9 (`v1.0.0` — Lancio Italia):** installer `.exe` firmato (Inno Setup + Code Signing), sito semplice con video demo da 90 secondi, prova gratuita, listino Base `290 €/anno` + Pro `590 €/anno` + Avvio Rapido `350 €`.
4. **Mesi 10–18 (Crescita + Espansione UE):** traduzione `i18n` (Inglese, Tedesco, Francese, Spagnolo), pagamenti UE con Paddle, nuovi moduli agganciati e (appena richiesto da clienti 5+ utenti) **Edizione Server PostgreSQL**.
