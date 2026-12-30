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
| **Semaforo Quota Settimanale** | **`🟢 VERDE`** *(ultimo valore registrato `2026-12-30`, **ora HH:MM da aggiornare al prossimo screenshot**: Gemini sett. `50%` rinnovo `~01/01/2027`, fascia 5h `87%`; riserva Claude/GPT invariata)* | `VERDE` = ok sviluppo/audit · `GIALLO` = solo `Low`/`Medium` · `ROSSO` = **STOP ricerche e task pesanti** (`SALTA QUOTE <singolo ID/azione>` salta solo la richiesta screenshot, **mai** il blocco `🔴 ROSSO`) |

---

## 2. Regole Ferree per Ogni Ricerca Programmata
1. **100% Sola Lettura:** la ricerca NON crea né modifica mai file applicativi del progetto (rispetta il Gate `AUTORIZZO`).
2. **Chat Separata Dedicata:** ogni ricerca parte sempre in una nuova chat dedicata, così la chat operativa resta pulita.
3. **Zero Giri a Vuoto:** se nessuna riga è `IN_CODA` oppure il semaforo è `🔴 ROSSO`, non si avvia nulla (0 token consumati; `SALTA QUOTE` non supera `🔴 ROSSO`).
4. **Controllo Stato Quote:** a chiusura sessione incollare lo screenshot aggiornato della barra quote (settimanale + 5h + crediti, con ora `HH:MM`) per calibrare subito la scelta (`Low`/`Medium`/`High`/`XHigh` vs stop).

---

## 2b. Strategia Operativa Token, Chat & Modelli
- **Fonte unica dei livelli modello:** vedi tabella *Single Source of Truth* in [regole_sviluppo_standard.md](governance/regole_sviluppo_standard.md) (`Low`, `Medium`, `High`, `XHigh` — i vecchi tag `flash`/`pro` nella colonna `Modello` sotto si mappano oggi a `Low`/`Medium` e `High`/`XHigh`).
- **Tenere `Enable AI credit overages` spento manualmente in UI Antigravity** quando non serve (l'assistente non può verificarlo né spegnerlo automaticamente).
- **Igiene chat (`1 chat = 1 obiettivo`):** cambiare chat alla chiusura di ogni blocco logico o ~25–30 scambi; evitare di incollare file interi o log lunghi (indicare solo il percorso).
- **Segnali proattivi e gate quote (`DEV-10`):**
  1. Avvisare esplicitamente quando *è il momento di cambiare chat*.
  2. Consigliare il modello esatto prima di task impegnativi (con riga pre-volo obbligatoria prima di ogni `invoke_subagent`).
  3. Chiedere *screenshot quote e residuo crediti* a `ripartiamo` / `apri sessione` / `chiudi sessione` e prima di ricerche/task pesanti (unica deroga utente: **`SALTA QUOTE <singolo ID/azione>`**).
- **Blocco `[HANDOFF]` standard (copia-incolla per nuova chat):**
```text
[HANDOFF] branch=<branch-attivo> | commit=<hash> | modello=Gemini Helium (Low)
STATO: <cosa è stato chiuso e verificato>
QUOTE: Sett=<X%> (reset <data>) | 5h=<Y%> (rilevato <AAAA-MM-GG HH:MM>) | Crediti=<Z> | Semaforo=<VERDE|GIALLO|ROSSO>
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
