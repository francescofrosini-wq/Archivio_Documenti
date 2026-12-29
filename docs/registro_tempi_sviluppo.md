# Registro Automatico Tempi, Risorse Gemini, Crescita & Costi — Archivio Documenti Pro

> **Aggiornato il:** `2026-12-29 07:21` · **Soglia pausa automatica:** `20 min` · **Cruscotto grafico locale:** `dev/dashboard_tempi.html`
> *(Generato automaticamente da `dev/report_tempi_risorse.py` — file di officina, mai incluso nell'installer distribuito ai clienti.)*

---

## 1. Cruscotto Sintetico (Dati Reali Cumulati Casa + Ufficio)

| Indicatore | Valore reale | Dettaglio |
| :--- | :---: | :--- |
| **Tempo Attivo Totale** | **`23.39 h`** (`1403.7 min`) | **Tuo:** `1157.5 min` (82.5%) · **AI + Subagent:** `246.2 min` (17.5%) |
| **Pause / Assenze escluse (`>20 min`)** | **`1203.8 min`** | Escluse in automatico (+ `0.0 min` rettifiche manuali) |
| **Risorse Gemini (Chat + Subagent)** | **`1545` chiamate** | Nuovi: `14,013,668` · Cache: `274,924,759` · Generati: `1,597,406` token |
| **Crescita Software Reale** | **`17,069` righe** | `73` file (`backend`: 8,711, `frontend`: 5,343, `tests`: 2,804, `60` test) |
| **Costo Sostenuto Stimato (Tu + AI)** | **`€ 1,012.80`** | Tempo (`€ 40/h`): `€ 935.80` · AI (`€ 22/m`): `€ 22.00` · API/Extra: `€ 55.00` |
| **Confronto Sviluppo Esterno (`€ 65/h`)** | **`€ 4,562.02`** | Stima equivalente affidando a tecnico esterno (3.0x ore) |
| **Costo Medio per 1.000 righe di codice** | **`€ 59.34`** | Indicatore storico di efficienza (migliora con tutte le sessioni Casa+Ufficio) |

---

## 2. Distribuzione del Lavoro per Fase (Crescita Software da Git)

```mermaid
xychart-beta
    title "Commit reali per categoria di lavoro"
    x-axis ["Nuove Funzioni", "Risoluzione Problemi", "Test & Collaudo QA", "Infrastruttura & Build", "Analisi, Strategia & Docs"]
    y-axis "Commit" 0 --> 26
    bar [11, 13, 7, 10, 24]
```

| Categoria | Commit reali | Peso % | Righe aggiunte |
| :--- | :---: | :---: | :---: |
| **Nuove Funzioni** | `11` | `16.9%` | `11,242` |
| **Risoluzione Problemi** | `13` | `20.0%` | `2,468` |
| **Test & Collaudo QA** | `7` | `10.8%` | `8,384` |
| **Infrastruttura & Build** | `10` | `15.4%` | `4,868` |
| **Analisi, Strategia & Docs** | `24` | `36.9%` | `6,041` |

---

## 3. Stima Costi Futuri (Basata sulla Storicità Reale — Tutte le Fasi Incluse)

> *Stima calcolata automaticamente sulla base storica corrente (funzioni + correzioni/bugfix + test + analisi) con tariffa tua `€ 40/h` e confronto esterno `€ 65/h`. Appena lanci `chiudi_sessione.bat` anche in Ufficio, la media si affina automaticamente con lo storico completo!*

| Release futura | Contenuto principale | Ore stimate | di cui Funzioni | di cui Fix + Test | Costo Tu + AI | Equivalente Esterno |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`v0.2.0`** | FatturaPA XML/P7M, Watch Folder & Email/PEC | `28.1 h` | `4.7 h` | `8.7 h` | **`€ 1,137.20`** | `€ 5,479.50` |
| **`v0.3.0`** | Riconciliazione Avanzata, Articoli & Bobine | `30.4 h` | `5.1 h` | `9.4 h` | **`€ 1,230.30`** | `€ 5,928.00` |
| **`v0.4.0`** | Cantieri/Commesse & Offerte/Listini | `32.8 h` | `5.5 h` | `10.1 h` | **`€ 1,327.40`** | `€ 6,396.00` |
| **`v0.5.0`** | Esportazioni Avanzate & Scalabilita DB | `25.7 h` | `4.3 h` | `7.9 h` | **`€ 1,040.10`** | `€ 5,011.50` |
| **`v1.0.0`** | Blindatura, Licenze, Pagamenti & Rilascio Commerciale | `37.4 h` | `6.3 h` | `11.5 h` | **`€ 1,513.60`** | `€ 7,293.00` |

---

## 4. Registro Sessioni Reali (Casa + Ufficio — Zero Doppioni)

| Data | PC | Chat | Modello | Tuo (min) | AI (min) | Attivo (min) | Pause escl. | Chiamate (Main+Sub) | Token (Nuovi / Cache / Gen.) |
| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 2026-12-25 | `CASA` | `9bf40e2e` | Gemini Neon (High) | `0.0` | `0.5` | **`0.5`** | `0.0` | `5+0` | `92,639` / `154,007` / `12,480` |
| 2026-12-25 | `CASA` | `3a29ea03` | Gemini Neon (High) | `113.6` | `30.1` | **`143.7`** | `396.3` | `112+0` | `1,366,757` / `27,270,546` / `273,780` |
| 2026-12-26 | `CASA` | `1c5efe00` | Gemini Neon (High) | `5.0` | `2.5` | **`7.5`** | `0.0` | `15+0` | `67,404` / `533,296` / `16,567` |
| 2026-12-26 | `CASA` | `35899350` | Gemini Neon (High) | `10.1` | `4.9` | **`15.0`** | `0.0` | `18+0` | `90,158` / `770,059` / `17,126` |
| 2026-12-26 | `CASA` | `1bd20590` | Gemini Neon (High) | `489.1` | `151.1` | **`640.2`** | `396.2` | `507+345` | `7,749,591` / `192,914,024` / `678,134` |
| 2026-12-26 | `CASA` | `d4f40323` | Gemini Neon (High) | `2.4` | `1.3` | **`3.7`** | `43.6` | `11+0` | `49,339` / `284,395` / `7,207` |
| 2026-12-27 | `CASA` | `e133efe9` | Gemini Neon (High) | `229.8` | `21.8` | **`251.6`** | `266.6` | `130+0` | `1,904,258` / `20,083,494` / `177,013` |
| 2026-12-27 | `CASA` | `320ae6f0` | Gemini Helium (XHigh) | `0.0` | `1.9` | **`1.9`** | `0.0` | `9+0` | `183,392` / `865,136` / `30,689` |
| 2026-12-27 | `CASA` | `64e29dfc` | Gemini Helium (XHigh) | `0.0` | `1.0` | **`1.0`** | `0.0` | `6+0` | `108,519` / `302,259` / `21,928` |
| 2026-12-28 | `CASA` | `6b4e1703` | Gemini Helium (Low) | `28.7` | `1.2` | **`29.9`** | `31.4` | `25+1` | `203,390` / `829,363` / `10,176` |
| 2026-12-28 | `CASA` | `f75b0601` | Gemini Helium (Low) | `5.8` | `1.0` | **`6.8`** | `0.0` | `11+0` | `47,642` / `240,771` / `5,823` |
| 2026-12-28 | `CASA` | `230a69e8` | Gemini Helium (Low) | `11.2` | `3.4` | **`14.6`** | `0.0` | `38+0` | `118,971` / `1,389,425` / `13,124` |
| 2026-12-28 | `CASA` | `6373c72d` | Gemini Helium (Low) | `11.3` | `0.4` | **`11.7`** | `0.0` | `12+0` | `58,636` / `352,068` / `5,701` |
| 2026-12-28 | `CASA` | `76748be4` | Gemini Helium (Low) | `4.3` | `0.6` | **`4.9`** | `0.0` | `10+0` | `60,104` / `250,804` / `3,198` |
| 2026-12-28 | `CASA` | `4e916277` | Gemini Helium (Low) | `24.9` | `0.5` | **`25.4`** | `0.0` | `18+0` | `51,049` / `589,408` / `9,935` |
| 2026-12-28 | `CASA` | `9116acd9` | Gemini Helium (Low) | `16.4` | `0.1` | **`16.5`** | `0.0` | `7+0` | `32,285` / `226,193` / `8,083` |
| 2026-12-28 | `CASA` | `fe8ea162` | Gemini Helium (Low) | `17.4` | `0.3` | **`17.7`** | `0.0` | `9+0` | `27,414` / `244,586` / `5,967` |
| 2026-12-28 | `CASA` | `b4dc5bf4` | Gemini Helium (Low) | `12.2` | `0.5` | **`12.7`** | `0.0` | `12+0` | `30,948` / `294,589` / `7,076` |
| 2026-12-28 | `CASA` | `6dbf0898` | Gemini Helium (Low) | `25.2` | `0.9` | **`26.1`** | `0.0` | `23+0` | `87,829` / `822,439` / `15,510` |
| 2026-12-28 | `CASA` | `da2fc591` | Gemini Helium (Low) | `7.9` | `1.4` | **`9.3`** | `0.0` | `20+0` | `75,134` / `1,006,359` / `16,760` |
| 2026-12-28 | `CASA` | `ac4516d6` | Gemini Helium (High) | `6.9` | `9.9` | **`16.8`** | `0.0` | `44+14` | `396,362` / `8,500,988` / `129,442` |
| 2026-12-28 | `CASA` | `639b9f99` | Gemini Helium (High) | `12.7` | `1.4` | **`14.1`** | `41.5` | `17+0` | `144,331` / `866,444` / `14,064` |
| 2026-12-28 | `CASA` | `b8ec5bd9` | Gemini Helium (High) | `93.6` | `8.0` | **`101.6`** | `28.2` | `98+0` | `915,192` / `14,769,247` / `97,176` |
| 2026-12-29 | `CASA` | `bf13df8c` | Gemini Helium (Low) | `29.0` | `1.5` | **`30.5`** | `0.0` | `28+0` | `152,324` / `1,364,859` / `20,447` |
