# Registro Automatico Tempi, Risorse Gemini, Crescita & Costi — Archivio Documenti Pro

> **Aggiornato il:** `2026-12-26 23:44` · **Soglia pausa automatica:** `20 min` · **Cruscotto grafico locale:** `dev/dashboard_tempi.html`
> *(Generato automaticamente da `dev/report_tempi_risorse.py` — file di officina, mai incluso nell'installer distribuito ai clienti.)*

---

## 1. Cruscotto Sintetico (Dati Reali Cumulati Casa + Ufficio)

| Indicatore | Valore reale | Dettaglio |
| :--- | :---: | :--- |
| **Tempo Attivo Totale** | **`6.75 h`** (`404.9 min`) | **Tuo:** `323.5 min` (79.9%) · **AI + Subagent:** `81.4 min` (20.1%) |
| **Pause / Assenze escluse (`>20 min`)** | **`491.3 min`** | Escluse in automatico (+ `0.0 min` rettifiche manuali) |
| **Risorse Gemini (Chat + Subagent)** | **`472` chiamate** | Nuovi: `4,552,922` · Cache: `78,637,481` · Generati: `553,486` token |
| **Crescita Software Reale** | **`13,478` righe** | `63` file (`backend`: 7,643, `frontend`: 3,471, `tests`: 2,153, `39` test) |
| **Costo Sostenuto Stimato (Tu + AI)** | **`€ 291.93`** | Tempo (`€ 40/h`): `€ 269.93` · AI (`€ 22/m`): `€ 22.00` · API/Extra: `€ 0.00` |
| **Confronto Sviluppo Esterno (`€ 65/h`)** | **`€ 1,315.92`** | Stima equivalente affidando a tecnico esterno (3.0x ore) |
| **Costo Medio per 1.000 righe di codice** | **`€ 21.66`** | Indicatore storico di efficienza (migliora con tutte le sessioni Casa+Ufficio) |

---

## 2. Distribuzione del Lavoro per Fase (Crescita Software da Git)

```mermaid
xychart-beta
    title "Commit reali per categoria di lavoro"
    x-axis ["Nuove Funzioni", "Risoluzione Problemi", "Test & Collaudo QA", "Infrastruttura & Build", "Analisi, Strategia & Docs"]
    y-axis "Commit" 0 --> 18
    bar [11, 3, 4, 4, 16]
```

| Categoria | Commit reali | Peso % | Righe aggiunte |
| :--- | :---: | :---: | :---: |
| **Nuove Funzioni** | `11` | `28.9%` | `11,242` |
| **Risoluzione Problemi** | `3` | `7.9%` | `862` |
| **Test & Collaudo QA** | `4` | `10.5%` | `3,641` |
| **Infrastruttura & Build** | `4` | `10.5%` | `2,290` |
| **Analisi, Strategia & Docs** | `16` | `42.1%` | `5,626` |

---

## 3. Stima Costi Futuri (Basata sulla Storicità Reale — Tutte le Fasi Incluse)

> *Stima calcolata automaticamente sulla base storica corrente (funzioni + correzioni/bugfix + test + analisi) con tariffa tua `€ 40/h` e confronto esterno `€ 65/h`. Appena lanci `chiudi_sessione.bat` anche in Ufficio, la media si affina automaticamente con lo storico completo!*

| Release futura | Contenuto principale | Ore stimate | di cui Funzioni | di cui Fix + Test | Costo Tu + AI | Equivalente Esterno |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`v0.2.0`** | FatturaPA XML/P7M, Watch Folder & Email/PEC | `9.6 h` | `2.8 h` | `1.8 h` | **`€ 397.20`** | `€ 1,872.00` |
| **`v0.3.0`** | Riconciliazione Avanzata, Articoli & Bobine | `10.4 h` | `3.0 h` | `1.9 h` | **`€ 430.30`** | `€ 2,028.00` |
| **`v0.4.0`** | Cantieri/Commesse & Offerte/Listini | `11.2 h` | `3.2 h` | `2.1 h` | **`€ 463.40`** | `€ 2,184.00` |
| **`v0.5.0`** | Esportazioni Avanzate & Scalabilita DB | `8.8 h` | `2.5 h` | `1.6 h` | **`€ 364.10`** | `€ 1,716.00` |
| **`v1.0.0`** | Blindatura, Licenze, Pagamenti & Rilascio Commerciale | `12.8 h` | `3.7 h` | `2.4 h` | **`€ 529.60`** | `€ 2,496.00` |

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
