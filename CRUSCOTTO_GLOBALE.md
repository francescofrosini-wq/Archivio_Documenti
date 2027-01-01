# CRUSCOTTO GLOBALE — Progetti, Scadenze e Blocchi

> **Vista trasversale leggera** (aggiornata solo quando cambiano tappe, date o blocchi esterni).
> All'avvio di ogni nuova chat l'assistente la controlla in silenzio: se tutto è in linea non stampa nulla di lungo; segnala in **2 righe** solo ritardi, bozze a metà o blocchi esterni.

---

## 1. Progetti Attivi

| Progetto | Stato attuale | Branch / Versione | Prossima tappa | Scadenza | Semaforo |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **Archivio Documenti Pro** | Sviluppo attivo (`PC Casa` ↔ `PC Ufficio`) | `feat/sync-cifrato` (`v0.1.5`, Schema `6`) | Collaudo reale `DEV 8766` (`MIG-14/19/20/21/22`) + `COM-21` | `2027-01-08` (`T1a`) / `2027-01-15` (`T1b`) | 🟡 |

---

## 2. Tappe e Date Obiettivo (`Archivio Documenti Pro`)

Fonte unica: [obiettivi_progetto.json](docs/obiettivi_progetto.json)

| Codice | Tappa | Data obiettivo | Nota rapida |
| :--- | :--- | :---: | :--- |
| `T1a-v0.1.1` | Scansioni reali, template, guardie & QA | `2027-01-08` | Spostata di +3 gg dal `2027-01-05` (decisione utente `2027-01-01`); verificare `TC-02`/`TC-03` e `TC-50` in [piano_collaudo_reale.md](docs/collaudi/piano_collaudo_reale.md) |
| `T1b-v0.1.2` | Rifinitura collaudo, Lucchetto/Undo, Comoli METEL | `2027-01-15` | In linea (`v0.1.5` già su `feat/sync-cifrato` con Sync cifrato + `MIG-14/19/20/21/22`) |
| `T1c-v0.2.0` | Ingressi automatici (XML/P7M, Watch Folder, PEC) | `2027-01-31` | — |
| `T2-v0.3.0` | Riconciliazione, prezzi, bobine & Ponte Danea | `2027-03-31` | — |
| `T3-PREBETA` | Blindatura Pre-Beta (Nuitka, Keygen, telemetria EU) | `2027-04-30` | — |
| `T4-BETA` | Beta chiusa (5–10 aziende) + Cantieri / Export | `2027-06-30` | — |
| `LANCIO-v1.0.0` | Lancio commerciale Italia & primi incassi | `2027-09-30` | — |

---

## 3. Blocchi Esterni, Attese e Ricerche in Coda

- **Sync cifrato 2 PC:** collaudo reale bidirezionale `UFFICIO → CASA` (`DEV 8766`) superato; verificare eventuale riallineamento `%USERPROFILE%\.gemini\GEMINI.md` su `PC Ufficio` al prossimo passaggio (vedi [STATO_CORRENTE.md](STATO_CORRENTE.md)).
- **Dipendenza da aggiornare:** `pillow 13.0.0` → `CVE-2026-137940` (`NON_SFRUTTABILE` oggi; fix in `Pillow >= 13.1.0`).
- **Ricerche `IN_CODA`:** `RIC-01..RIC-05` in [coda_ricerche.md](docs/coda_ricerche.md) (verificare sempre lo stato quote e il TTL in [STATO_CORRENTE.md](STATO_CORRENTE.md), unica fonte viva, prima di avviare ricerche o subagent pesanti).

---

## 4. Mappa "4 Cassetti" (Dove vive ogni cosa)

1. **Cruscotto & Tempi:** `STATO_CORRENTE.md` + `CRUSCOTTO_GLOBALE.md` + `docs/registro_tempi_sviluppo.md`
2. **Coda Idee & Lavori:** `CODA_LAVORI.md` + `docs/idee_e_promemoria.md`
3. **Archivio Approfondimenti:** `docs/business/`, `docs/ricerche/`, `docs/specifiche/`, `docs/collaudi/`
4. **Regole & Telaio Comune:** `docs/governance/`
