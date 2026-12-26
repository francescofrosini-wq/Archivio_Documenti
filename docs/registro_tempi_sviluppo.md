# Registro Automatico Tempi, Risorse Gemini, Crescita & Costi — Archivio Documenti Pro

> **Aggiornato il:** `2026-12-26 22:53` · **Soglia pausa automatica:** `20 min` · **Cruscotto grafico locale:** `dev/dashboard_tempi.html`
> *(Generato automaticamente da `dev/report_tempi_risorse.py` — file di officina, mai incluso nell'installer distribuito ai clienti.)*

---

## 1. Cruscotto Sintetico (Dati Reali Cumulati Casa + Ufficio)

| Indicatore | Valore reale | Dettaglio |
| :--- | :---: | :--- |
| **Tempo Attivo Totale** | **`5.90 h`** (`353.8 min`) | **Tuo:** `278.8 min` (78.8%) · **AI + Subagent:** `75.0 min` (21.2%) |
| **Pause / Assenze escluse (`>20 min`)** | **`491.3 min`** | Escluse in automatico (+ `0.0 min` rettifiche manuali) |
| **Risorse Gemini (Chat + Subagent)** | **`435` chiamate** | Nuovi: `3,102,214` · Cache: `67,024,142` · Generati: `525,115` token |
| **Crescita Software Reale** | **`13,478` righe** | `63` file (`backend`: 7,643, `frontend`: 3,471, `tests`: 2,153, `39` test) |
| **Costo Sostenuto Stimato (Tu + AI)** | **`€ 257.87`** | Tempo (`€ 40/h`): `€ 235.87` · AI (`€ 22/m`): `€ 22.00` · API/Extra: `€ 0.00` |
| **Confronto Sviluppo Esterno (`€ 65/h`)** | **`€ 1,149.85`** | Stima equivalente affidando a tecnico esterno (3.0x ore) |
| **Costo Medio per 1.000 righe di codice** | **`€ 19.13`** | Indicatore storico di efficienza (migliora con tutte le sessioni Casa+Ufficio) |

---

## 2. Distribuzione del Lavoro per Fase (Crescita Software da Git)

```mermaid
xychart-beta
    title "Commit reali per categoria di lavoro"
    x-axis ["Nuove Funzioni", "Risoluzione Problemi", "Test & Collaudo QA", "Infrastruttura & Build", "Analisi, Strategia & Docs"]
    y-axis "Commit" 0 --> 13
    bar [11, 3, 4, 4, 11]
```

| Categoria | Commit reali | Peso % | Righe aggiunte |
| :--- | :---: | :---: | :---: |
| **Nuove Funzioni** | `11` | `33.3%` | `11,242` |
| **Risoluzione Problemi** | `3` | `9.1%` | `862` |
| **Test & Collaudo QA** | `4` | `12.1%` | `3,641` |
| **Infrastruttura & Build** | `4` | `12.1%` | `2,290` |
| **Analisi, Strategia & Docs** | `11` | `33.3%` | `5,579` |

---

## 3. Stima Costi Futuri (Basata sulla Storicità Reale — Tutte le Fasi Incluse)

> *Stima calcolata automaticamente sulla base storica corrente (funzioni + correzioni/bugfix + test + analisi) con tariffa tua `€ 40/h` e confronto esterno `€ 65/h`. Appena lanci `chiudi_sessione.bat` anche in Ufficio, la media si affina automaticamente con lo storico completo!*

| Release futura | Contenuto principale | Ore stimate | di cui Funzioni | di cui Fix + Test | Costo Tu + AI | Equivalente Esterno |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`v0.2.0`** | FatturaPA XML/P7M, Watch Folder & Email/PEC | `9.6 h` | `3.2 h` | `2.0 h` | **`€ 397.20`** | `€ 1,872.00` |
| **`v0.3.0`** | Riconciliazione Avanzata, Articoli & Bobine | `10.4 h` | `3.5 h` | `2.2 h` | **`€ 430.30`** | `€ 2,028.00` |
| **`v0.4.0`** | Cantieri/Commesse & Offerte/Listini | `11.2 h` | `3.7 h` | `2.4 h` | **`€ 463.40`** | `€ 2,184.00` |
| **`v0.5.0`** | Esportazioni Avanzate & Scalabilita DB | `8.8 h` | `2.9 h` | `1.9 h` | **`€ 364.10`** | `€ 1,716.00` |
| **`v1.0.0`** | Blindatura, Licenze, Pagamenti & Rilascio Commerciale | `12.8 h` | `4.3 h` | `2.7 h` | **`€ 529.60`** | `€ 2,496.00` |

---

## 4. Registro Sessioni Reali (Casa + Ufficio — Zero Doppioni)

| Data | PC | Chat | Modello | Tuo (min) | AI (min) | Attivo (min) | Pause escl. | Chiamate (Main+Sub) | Token (Nuovi / Cache / Gen.) |
| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 2026-12-25 | `CASA` | `9bf40e2e` | Gemini Neon (High) | `0.0` | `0.5` | **`0.5`** | `0.0` | `5+0` | `92,639` / `154,007` / `12,480` |
| 2026-12-25 | `CASA` | `3a29ea03` | Gemini Neon (High) | `113.6` | `30.1` | **`143.7`** | `396.3` | `112+0` | `1,366,757` / `27,270,546` / `273,780` |
| 2026-12-26 | `CASA` | `1c5efe00` | Gemini Neon (High) | `5.0` | `2.5` | **`7.5`** | `0.0` | `15+0` | `67,404` / `533,296` / `16,567` |
| 2026-12-26 | `CASA` | `35899350` | Gemini Neon (High) | `10.1` | `4.9` | **`15.0`** | `0.0` | `18+0` | `90,158` / `770,059` / `17,126` |
| 2026-12-26 | `CASA` | `1bd20590` | Gemini Neon (High) | `147.7` | `35.7` | **`183.4`** | `51.4` | `162+112` | `1,435,917` / `38,011,839` / `197,955` |
| 2026-12-26 | `CASA` | `d4f40323` | Gemini Neon (High) | `2.4` | `1.3` | **`3.7`** | `43.6` | `11+0` | `49,339` / `284,395` / `7,207` |
