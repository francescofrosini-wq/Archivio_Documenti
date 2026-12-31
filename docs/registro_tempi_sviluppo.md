# Registro Automatico Tempi, Risorse Gemini, Crescita & Costi — Archivio Documenti Pro

> **Aggiornato il:** `2026-12-31 16:30` · **Soglia pausa automatica:** `20 min` · **Cruscotto grafico locale:** `dev/dashboard_tempi.html`
> *(Generato automaticamente da `dev/report_tempi_risorse.py` — file di officina, mai incluso nell'installer distribuito ai clienti.)*

---

## 1. Cruscotto Sintetico (Dati Reali Cumulati Casa + Ufficio)

| Indicatore | Valore reale | Dettaglio |
| :--- | :---: | :--- |
| **Tempo Attivo Totale** | **`39.72 h`** (`2383.2 min`) | **Tuo:** `1907.0 min` (80.0%) · **AI + Subagent:** `476.2 min` (20.0%) |
| **Pause / Assenze escluse (`>20 min`)** | **`4703.4 min`** | Escluse in automatico (+ `0.0 min` rettifiche manuali) |
| **Risorse Gemini (Chat + Subagent)** | **`3247` chiamate** | Nuovi: `28,268,424` · Cache: `481,289,162` · Generati: `4,151,570` token |
| **Crescita Software Reale** | **`30,281` righe** | `104` file (`backend`: 15,111, `frontend`: 6,547, `tests`: 8,385, `200` test) |
| **Costo Sostenuto Stimato (Tu + AI)** | **`€ 1,687.80`** | Tempo (`€ 40/h`): `€ 1,588.80` · AI (`€ 22/m`): `€ 22.00` · API/Extra: `€ 77.00` |
| **Confronto Sviluppo Esterno (`€ 65/h`)** | **`€ 7,745.40`** | Stima equivalente affidando a tecnico esterno (3.0x ore) |
| **Costo Medio per 1.000 righe di codice** | **`€ 55.74`** | Indicatore storico di efficienza (migliora con tutte le sessioni Casa+Ufficio) |

---

## 2. Distribuzione del Lavoro per Fase (Crescita Software da Git)

```mermaid
xychart-beta
    title "Commit reali per categoria di lavoro"
    x-axis ["Nuove Funzioni", "Risoluzione Problemi", "Test & Collaudo QA", "Infrastruttura & Build", "Analisi, Strategia & Docs"]
    y-axis "Commit" 0 --> 38
    bar [18, 23, 9, 14, 36]
```

| Categoria | Commit reali | Peso % | Righe aggiunte |
| :--- | :---: | :---: | :---: |
| **Nuove Funzioni** | `18` | `18.0%` | `17,843` |
| **Risoluzione Problemi** | `23` | `23.0%` | `7,111` |
| **Test & Collaudo QA** | `9` | `9.0%` | `11,900` |
| **Infrastruttura & Build** | `14` | `14.0%` | `8,157` |
| **Analisi, Strategia & Docs** | `36` | `36.0%` | `10,201` |

---

## 3. Stima Costi Futuri (Basata sulla Storicità Reale — Tutte le Fasi Incluse)

> *Stima calcolata automaticamente sulla base storica corrente (funzioni + correzioni/bugfix + test + analisi) con tariffa tua `€ 40/h` e confronto esterno `€ 65/h`. Appena lanci `chiudi_sessione.bat` anche in Ufficio, la media si affina automaticamente con lo storico completo!*

| Release futura | Contenuto principale | Ore stimate | di cui Funzioni | di cui Fix + Test | Costo Tu + AI | Equivalente Esterno |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`v0.2.0`** | FatturaPA XML/P7M, Watch Folder & Email/PEC | `47.6 h` | `8.6 h` | `15.2 h` | **`€ 1,917.20`** | `€ 9,282.00` |
| **`v0.3.0`** | Riconciliazione Avanzata, Articoli & Bobine | `51.6 h` | `9.3 h` | `16.5 h` | **`€ 2,078.30`** | `€ 10,062.00` |
| **`v0.4.0`** | Cantieri/Commesse & Offerte/Listini | `55.6 h` | `10.0 h` | `17.8 h` | **`€ 2,239.40`** | `€ 10,842.00` |
| **`v0.5.0`** | Esportazioni Avanzate & Scalabilita DB | `43.7 h` | `7.9 h` | `14.0 h` | **`€ 1,760.10`** | `€ 8,521.50` |
| **`v1.0.0`** | Blindatura, Licenze, Pagamenti & Rilascio Commerciale | `63.5 h` | `11.4 h` | `20.3 h` | **`€ 2,557.60`** | `€ 12,382.50` |

---

## 4. Registro Sessioni Reali (Casa + Ufficio — Zero Doppioni)

| Data | PC | Chat | Modello | Tuo (min) | AI (min) | Attivo (min) | Pause escl. | Chiamate (Main+Sub) | Token (Nuovi / Cache / Gen.) |
| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 2026-12-25 | `CASA` | `9bf40e2e` | Gemini Neon (High) | `0.0` | `0.5` | **`0.5`** | `0.0` | `5+0` | `92,639` / `154,007` / `12,480` |
| 2026-12-25 | `CASA` | `3a29ea03` | Gemini Neon (High) | `113.6` | `30.1` | **`143.7`** | `396.3` | `112+0` | `1,366,757` / `27,270,546` / `273,780` |
| 2026-12-26 | `UFFICIO` | `0ec14537` | Gemini Neon (High) | `26.1` | `10.7` | **`36.8`** | `0.0` | `44+0` | `227,525` / `2,273,595` / `39,383` |
| 2026-12-26 | `UFFICIO` | `063d3bc0` | Gemini Neon (High) | `230.4` | `63.8` | **`294.2`** | `2705.1` | `307+3` | `2,567,287` / `65,660,073` / `428,526` |
| 2026-12-26 | `CASA` | `1c5efe00` | Gemini Neon (High) | `5.0` | `2.5` | **`7.5`** | `0.0` | `15+0` | `67,404` / `533,296` / `16,567` |
| 2026-12-26 | `UFFICIO` | `da8f6674` | Gemini Neon (High) | `14.4` | `4.9` | **`19.3`** | `0.0` | `36+0` | `115,462` / `2,287,894` / `27,734` |
| 2026-12-26 | `CASA` | `35899350` | Gemini Neon (High) | `10.1` | `4.9` | **`15.0`** | `0.0` | `18+0` | `90,158` / `770,059` / `17,126` |
| 2026-12-26 | `CASA` | `1bd20590` | Gemini Neon (High) | `489.1` | `151.1` | **`640.2`** | `396.2` | `507+345` | `7,749,591` / `192,914,024` / `678,134` |
| 2026-12-26 | `CASA` | `d4f40323` | Gemini Neon (High) | `2.4` | `1.3` | **`3.7`** | `43.6` | `11+0` | `49,339` / `284,395` / `7,207` |
| 2026-12-27 | `CASA` | `e133efe9` | Gemini Neon (High) | `229.8` | `21.8` | **`251.6`** | `266.6` | `130+0` | `1,904,258` / `20,083,494` / `177,013` |
| 2026-12-27 | `CASA` | `320ae6f0` | Gemini Helium (XHigh) | `0.0` | `1.9` | **`1.9`** | `0.0` | `9+0` | `183,392` / `865,136` / `30,689` |
| 2026-12-27 | `CASA` | `64e29dfc` | Gemini Helium (XHigh) | `0.0` | `1.0` | **`1.0`** | `0.0` | `6+0` | `108,519` / `302,259` / `21,928` |
| 2026-12-28 | `CASA` | `6b4e1703` | Gemini Helium (Low) | `28.7` | `1.2` | **`29.9`** | `31.4` | `25+1` | `203,390` / `829,363` / `10,176` |
| 2026-12-28 | `CASA` | `f75b0601` | Gemini Helium (Low) | `5.8` | `1.0` | **`6.8`** | `0.0` | `11+0` | `47,642` / `240,771` / `5,823` |
| 2026-12-28 | `UFFICIO` | `fa9814aa` | Gemini Helium (Low) | `11.1` | `1.3` | **`12.4`** | `0.0` | `15+0` | `119,574` / `405,228` / `7,308` |
| 2026-12-28 | `UFFICIO` | `8f678566` | Gemini Helium (Low) | `44.0` | `0.2` | **`44.2`** | `35.6` | `21+0` | `80,374` / `685,180` / `14,565` |
| 2026-12-28 | `UFFICIO` | `5735ecd3` | Gemini Helium (Low) | `12.0` | `2.0` | **`14.0`** | `0.0` | `24+0` | `91,652` / `921,998` / `10,581` |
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
| 2026-12-29 | `CASA` | `bf13df8c` | Gemini Helium (Low) | `49.3` | `3.3` | **`52.6`** | `650.3` | `50+0` | `354,252` / `2,897,342` / `25,077` |
| 2026-12-29 | `UFFICIO` | `1edc0b76` | Gemini Helium (Low) | `2.1` | `0.5` | **`2.6`** | `0.0` | `9+0` | `43,369` / `217,020` / `3,079` |
| 2026-12-29 | `CASA` | `e3d5f1a4` | Gemini Helium (Low) | `19.4` | `2.8` | **`22.2`** | `0.0` | `34+0` | `105,259` / `1,080,892` / `11,667` |
| 2026-12-29 | `CASA` | `46d716d4` | Gemini Helium (Low) | `25.6` | `2.3` | **`27.9`** | `0.0` | `32+0` | `101,613` / `1,799,525` / `18,451` |
| 2026-12-29 | `CASA` | `7350c4d0` | Gemini Helium (XHigh) | `10.5` | `3.4` | **`13.9`** | `0.0` | `24+0` | `494,100` / `1,259,587` / `40,557` |
| 2026-12-29 | `CASA` | `f4e95113` | Gemini Helium (High) | `14.2` | `5.0` | **`19.2`** | `46.5` | `16+6` | `140,652` / `635,689` / `27,608` |
| 2026-12-29 | `CASA` | `5a8cab40` | Gemini Helium (Low) | `8.2` | `0.8` | **`9.0`** | `0.0` | `14+0` | `114,624` / `361,873` / `9,528` |
| 2026-12-29 | `CASA` | `3aceaaee` | Gemini Helium (Medium) | `10.8` | `1.3` | **`12.1`** | `0.0` | `22+0` | `116,008` / `679,373` / `14,094` |
| 2026-12-29 | `CASA` | `79a6cd87` | Gemini Helium (High) | `15.8` | `7.1` | **`22.9`** | `0.0` | `46+0` | `418,586` / `4,552,983` / `98,138` |
| 2026-12-29 | `CASA` | `6a90f35f` | Gemini Helium (High) | `29.9` | `10.0` | **`39.9`** | `0.0` | `72+0` | `585,518` / `11,997,058` / `128,722` |
| 2026-12-29 | `CASA` | `55373cd7` | Gemini Helium (High) | `58.0` | `15.2` | **`73.2`** | `0.0` | `124+18` | `1,074,624` / `25,778,301` / `147,131` |
| 2026-12-30 | `CASA` | `536b116a` | Gemini Helium (Medium) | `47.1` | `18.4` | **`65.5`** | `0.0` | `121+56` | `663,517` / `16,086,454` / `112,290` |
| 2026-12-30 | `CASA` | `8b7fc01b` | Gemini Helium (Medium) | `9.3` | `6.6` | **`15.9`** | `0.0` | `53+0` | `421,710` / `6,517,802` / `86,092` |
| 2026-12-30 | `CASA` | `8f17695b` | Gemini Helium (Medium) | `14.3` | `1.1` | **`15.4`** | `22.9` | `19+0` | `98,682` / `508,638` / `9,513` |
| 2026-12-30 | `CASA` | `880fe498` | Gemini Helium (High) | `24.6` | `5.4` | **`30.0`** | `39.2` | `70+0` | `735,673` / `6,131,438` / `46,885` |
| 2026-12-30 | `CASA` | `a58cf3e6` | Gemini Helium (Medium) | `9.4` | `5.6` | **`15.0`** | `0.0` | `60+0` | `479,394` / `3,997,159` / `35,247` |
| 2026-12-30 | `CASA` | `38cecc7a` | Gemini Helium (XHigh) | `26.9` | `20.4` | **`47.3`** | `0.0` | `75+45` | `1,691,062` / `14,237,166` / `293,251` |
| 2026-12-30 | `CASA` | `a350c7b9` | Gemini Helium (XHigh) | `1.8` | `5.9` | **`7.7`** | `0.0` | `13+17` | `300,549` / `2,495,107` / `86,693` |
| 2026-12-30 | `CASA` | `ac92e97d` | Gemini Helium (XHigh) | `29.6` | `6.9` | **`36.5`** | `0.0` | `33+17` | `616,251` / `7,132,868` / `154,393` |
| 2026-12-31 | `CASA` | `475fc021` | Gemini Helium (XHigh) | `12.8` | `10.4` | **`23.2`** | `0.0` | `44+40` | `1,066,403` / `9,932,579` / `239,414` |
| 2026-12-31 | `CASA` | `37b280b6` | Gemini Helium (XHigh) | `12.8` | `8.8` | **`21.6`** | `0.0` | `48+41` | `942,823` / `11,299,190` / `277,418` |
| 2026-12-31 | `CASA` | `b32b212c` | Gemini Helium (XHigh) | `3.7` | `5.9` | **`9.6`** | `0.0` | `31+14` | `561,036` / `5,286,153` / `171,342` |
| 2026-12-31 | `UFFICIO` | `6e060c33` | Gemini Hydrogen (Medium) | `4.4` | `1.5` | **`5.9`** | `0.0` | `16+0` | `79,501` / `611,097` / `9,924` |
