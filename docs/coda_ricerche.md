# Coda Ricerche Autonome & Gestione Quote — Archivio Documenti Pro

> **Scopo:** registro snello e riutilizzabile (copiabile in qualsiasi progetto futuro) per gestire ricerche di approfondimento in **100% sola lettura** nelle fasce in cui non sei al PC, **senza mai bruciare la quota settimanale**.
> *(Documento di officina: non entra mai nell'installer distribuito ai clienti.)*

---

## 1. Profilo Orari, PC & Protezione Quote (Modificabile in 10 secondi)

| Parametro | Valore attuale | Significato |
| :--- | :--- | :--- |
| **PC sempre acceso** | `PC Casa (24/7)` | Host di esecuzione delle ricerche programmate |
| **Fasce in cui SEI occupato (lavoro/cantiere)** | `Lun–Ven 07:45–18:00` · `Sab 07:45–11:00` *(salvo festività italiane)* | Fasce sicure per eventuali ricerche |
| **Fasce in cui LAVORI al PC (protette!)** | `Lun–Ven 18:00–23:00` · `Sab 11:00+` · `Dom & Festivi` | **Vietato** lanciare ricerche automatiche qui o nelle 4–5 ore precedenti |
| **Fascia d'oro ricerche** | **`Lun–Ven 09:00`** *(solo giorni feriali non festivi)* | 9 ore piene di margine prima delle `18:00` |
| **Fascia secondaria** | `01:30` *(solo su tua richiesta esplicita la sera)* | Se stacchi entro le `23:00` e la mattina dopo non sei al PC |
| **Modalità attiva** | **`A — Su conferma serale`** | Nessuna ricerca parte alla cieca: decidi tu a chiusura sessione |
| **Budget settimanale massimo** | **`Max 2 ricerche / settimana`** | Preserva l'80–85% della quota settimanale per lo sviluppo insieme |
| **Semaforo Quota Settimanale** | **`🔴 ROSSO`** *(aggiornato 28/12/2026: Gemini `0%`, overage `30/5.000`, reset `~02/01/2027`; Claude/GPT `37%`, reset `~04/01/2027`)* | `VERDE` = ok `flash`/`pro` · `GIALLO` = solo `flash` (max 1) · `ROSSO` = **STOP totale** |

---

## 2. Regole Ferree per Ogni Ricerca Programmata
1. **100% Sola Lettura:** la ricerca NON crea né modifica mai file applicativi del progetto (rispetta il Gate `AUTORIZZO`).
2. **Chat Separata Dedicata:** ogni ricerca parte sempre in una nuova chat dedicata, così la chat operativa resta pulita.
3. **Zero Giri a Vuoto:** se nessuna riga è `IN_CODA` oppure il semaforo è `🔴 ROSSO`, non si avvia nulla (0 token consumati).
4. **Controllo Stato Quote:** a chiusura sessione puoi indicare il colore del semaforo (`verde`/`giallo`/`rosso`) o incollare uno screenshot della barra quote per calibrare subito la scelta (`flash` vs `pro` vs `stop`).

---

## 2b. Strategia Operativa Token, Chat & Modelli
- **Modello default quotidiano:** `Gemini Helium Low` (lavoro ordinario, analisi puntuali, modifiche mirate, test, Git).
- **Riserva Claude/GPT (`37%`):** solo per bug complessi, refactoring delicati o revisione *Avvocato del Diavolo* pre-rilascio.
- **Modelli `pro` / `High`:** sospesi finché Gemini resta `🔴 ROSSO` (salvo urgenza esplicita coperta da crediti AI).
- **Igiene chat (`1 chat = 1 obiettivo`):** cambiare chat alla chiusura di ogni blocco logico o quando il contesto cresce troppo; evitare di incollare file interi o log lunghi (indicare solo il percorso).
- **Segnali proattivi richiesti all'assistente:**
  1. Avvisare esplicitamente quando *è il momento di cambiare chat*.
  2. Consigliare il modello/velocità prima di task impegnativi *(il cambio nel selettore lo fa sempre l'utente)*.
  3. Chiedere *screenshot quote e residuo crediti* a inizio/fine sessione o prima di ricerche/task pesanti.
- **Blocco `[HANDOFF]` standard (copia-incolla per nuova chat):**
```text
[HANDOFF] branch=sviluppo-v0 | commit=<hash> | modello=Gemini Helium Low
STATO: <cosa è stato chiuso e verificato>
QUOTE: Gemini=0% (overage 30/5000, reset 02/01) | Claude/GPT=37% (reset 04/01) | Semaforo=ROSSO
PROSSIMO: <unico obiettivo preciso della nuova chat>
```

---

## 3. Registro Coda Ricerche

> Stati ammessi: `IN_CODA` | `PROGRAMMATA` | `FATTA` | `RIMANDATA`

| ID | Stato | Priorità | Modello | Rif. | Tema & Obiettivo della Ricerca (Sola Lettura) | Data / Chat Esito |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `RIC-00a` | `FATTA` | Alta | `pro` | `v0.1.2` / `v0.2.0` | Progettazione fix DDT multipagina (Pancani) + UX affiancamento + Studio preparatorio `v0.2.0` (FatturaPA XML/`.p7m`, Watch Folder, PEC `postacert.eml`). | `2026-12-27` *(chat dedicata completata)* |
| `RIC-00b` | `FATTA` | Alta | `pro` | Business | Analisi critica piani Google Antigravity/Gemini, quote, intestazione costi (persona fisica vs S.r.l. impianti elettrici vs nuova società) e piano per incassare entro l'anno. | `2026-12-27` *(chat dedicata completata)* |
| `RIC-01` | `IN_CODA` | Alta *(Tappa 2)* | `flash` | `MOD-07` | **Comparto Termoidraulico / ITS & Listini METEL:** (1) verificare formati export DDT strutturati a costo `0 €` e tracciati listini per **ANGAISA `.ANG`**, **Cambielli**, **Idrocentro**, **Clerici**, **Comini**, **DomusPartes / IdroLAB**; (2) approfondire pro/contro legali e pratici di **Listini METEL** (*BYO-Subscription* Client METEL 240 €/anno via Watch Folder vs *Partner/MOP*) e differenze operative `020`/`021`/`022`. | — |
| `RIC-02` | `IN_CODA` | Media *(Pre-Beta)* | `flash` | `COM-24` | **Provider AI Enterprise UE a Pagamento & Scudi Costi:** confronto aggiornato su costi per 1.000 pagine DDT, DPA Zero-Training in UE, SLA e preavvisi cambi modello tra **Google Vertex AI UE**, **Mistral AI (Francia/UE)**, **Azure OpenAI Milano** e **AWS Bedrock UE**. | — |
| `RIC-03` | `IN_CODA` | Alta *(Notturna)* | `pro` | Mercato / `COM-22` | **Approfondimento pesante su Pillar (`pillar.it`):** analisi completa di funzionalità, pricing reale/stimato, stack/sub-responsabili AI, privacy/GDPR/DPA, punti di forza/debolezza, recensioni utenti reali (Trustpilot/forum) e confronto dettagliato vs *Archivio Documenti Pro*. | — |
| `RIC-04` | `IN_CODA` | Alta *(Notturna)* | `pro` | Business | **Fonti europee/italiane, bandi e agevolazioni per la nuova società:** mappatura aggiornata di bandi nazionali/regionali/UE per startup/PMI software, digitalizzazione/AI, contributi a fondo perduto, finanza agevolata (es. Invitalia, Transizione 5.0/4.0, camere di commercio, bandi regionali) con requisiti e scadenze. | — |
| `RIC-05` | `IN_CODA` | Media *(Notturna)* | `pro` | Mercato / `COM-22` | **Competitor simili a Pillar in commercio (Italia & Europa):** ricerca su gestionali AI/documentali/cantiere europei (es. settori edilizia, impiantistica, elettricisti, termoidraulici), modelli di prezzo, posizionamento privacy/local-first vs cloud SaaS e spazi di mercato scoperti. | — |
