# Registro Automatico Tempi, Risorse Gemini, Crescita & Costi — Archivio Documenti Pro

> **Aggiornato il:** `2026-12-29 00:53` · **Soglia pausa automatica:** `20 min` · **Cruscotto grafico locale:** `dev/dashboard_tempi.html`
> *(Generato automaticamente da `dev/report_tempi_risorse.py` — file di officina, mai incluso nell'installer distribuito ai clienti.)*

---

## 1. Cruscotto Sintetico (Dati Reali Cumulati Casa + Ufficio)

| Indicatore | Valore reale | Dettaglio |
| :--- | :---: | :--- |
| **Tempo Attivo Totale** | **`8.25 h`** (`494.8 min`) | **Tuo:** `406.2 min` (82.1%) · **AI + Subagent:** `88.6 min` (17.9%) |
| **Pause / Assenze escluse (`>20 min`)** | **`519.5 min`** | Escluse in automatico (+ `0.0 min` rettifiche manuali) |
| **Risorse Gemini (Chat + Subagent)** | **`559` chiamate** | Nuovi: `5,437,320` · Cache: `90,803,697` · Generati: `647,055` token |
| **Crescita Software Reale** | **`17,069` righe** | `73` file (`backend`: 8,711, `frontend`: 5,343, `tests`: 2,804, `60` test) |
| **Costo Sostenuto Stimato (Tu + AI)** | **`€ 351.87`** | Tempo (`€ 40/h`): `€ 329.87` · AI (`€ 22/m`): `€ 22.00` · API/Extra: `€ 0.00` |
| **Confronto Sviluppo Esterno (`€ 65/h`)** | **`€ 1,608.10`** | Stima equivalente affidando a tecnico esterno (3.0x ore) |
| **Costo Medio per 1.000 righe di codice** | **`€ 20.61`** | Indicatore storico di efficienza (migliora con tutte le sessioni Casa+Ufficio) |

---

## 2. Distribuzione del Lavoro per Fase (Crescita Software da Git)

```mermaid
xychart-beta
    title "Commit reali per categoria di lavoro"
    x-axis ["Nuove Funzioni", "Risoluzione Problemi", "Test & Collaudo QA", "Infrastruttura & Build", "Analisi, Strategia & Docs"]
    y-axis "Commit" 0 --> 26
    bar [11, 13, 7, 9, 24]
```

| Categoria | Commit reali | Peso % | Righe aggiunte |
| :--- | :---: | :---: | :---: |
| **Nuove Funzioni** | `11` | `17.2%` | `11,242` |
| **Risoluzione Problemi** | `13` | `20.3%` | `2,468` |
| **Test & Collaudo QA** | `7` | `10.9%` | `8,384` |
| **Infrastruttura & Build** | `9` | `14.1%` | `4,624` |
| **Analisi, Strategia & Docs** | `24` | `37.5%` | `6,041` |

---

## 3. Stima Costi Futuri (Basata sulla Storicità Reale — Tutte le Fasi Incluse)

> *Stima calcolata automaticamente sulla base storica corrente (funzioni + correzioni/bugfix + test + analisi) con tariffa tua `€ 40/h` e confronto esterno `€ 65/h`. Appena lanci `chiudi_sessione.bat` anche in Ufficio, la media si affina automaticamente con lo storico completo!*

| Release futura | Contenuto principale | Ore stimate | di cui Funzioni | di cui Fix + Test | Costo Tu + AI | Equivalente Esterno |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`v0.2.0`** | FatturaPA XML/P7M, Watch Folder & Email/PEC | `9.8 h` | `1.7 h` | `3.1 h` | **`€ 405.20`** | `€ 1,911.00` |
| **`v0.3.0`** | Riconciliazione Avanzata, Articoli & Bobine | `10.7 h` | `1.8 h` | `3.3 h` | **`€ 442.30`** | `€ 2,086.50` |
| **`v0.4.0`** | Cantieri/Commesse & Offerte/Listini | `11.5 h` | `2.0 h` | `3.6 h` | **`€ 475.40`** | `€ 2,242.50` |
| **`v0.5.0`** | Esportazioni Avanzate & Scalabilita DB | `9.0 h` | `1.5 h` | `2.8 h` | **`€ 372.10`** | `€ 1,755.00` |
| **`v1.0.0`** | Blindatura, Licenze, Pagamenti & Rilascio Commerciale | `13.1 h` | `2.3 h` | `4.1 h` | **`€ 541.60`** | `€ 2,554.50` |

---

## 4. Registro Sessioni Reali (Casa + Ufficio — Zero Doppioni)

| Data | PC | Chat | Modello | Tuo (min) | AI (min) | Attivo (min) | Pause escl. | Chiamate (Main+Sub) | Token (Nuovi / Cache / Gen.) |
| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 2026-12-25 | `CASA` | `9bf40e2e` | Gemini Neon (High) | `0.0` | `0.5` | **`0.5`** | `0.0` | `5+0` | `92,639` / `154,007` / `12,480` |
| 2026-12-25 | `CASA` | `3a29ea03` | Gemini Neon (High) | `113.6` | `30.1` | **`143.7`** | `396.3` | `112+0` | `1,366,757` / `27,270,546` / `273,780` |
| 2026-12-26 | `CASA` | `1c5efe00` | Gemini Neon (High) | `5.0` | `2.5` | **`7.5`** | `0.0` | `15+0` | `67,404` / `533,296` / `16,567` |
| 2026-12-26 | `CASA` | `35899350` | Gemini Neon (High) | `10.1` | `4.9` | **`15.0`** | `0.0` | `18+0` | `90,158` / `770,059` / `17,126` |
| 2026-12-26 | `CASA` | `1bd20590` | Gemini Neon (High) | `192.4` | `42.1` | **`234.5`** | `51.4` | `199+112` | `2,886,625` / `49,625,178` / `226,326` |
| 2026-12-26 | `CASA` | `d4f40323` | Gemini Neon (High) | `2.4` | `1.3` | **`3.7`** | `43.6` | `11+0` | `49,339` / `284,395` / `7,207` |
| 2026-12-28 | `CASA` | `b8ec5bd9` | Gemini Helium (High) | `82.7` | `7.2` | **`89.9`** | `28.2` | `87+0` | `884,398` / `12,166,216` / `93,569` |
