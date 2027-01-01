# STATO CORRENTE — <Nome Progetto>

> **Unica lavagna viva del progetto** (sempre sovrascritta, mai un diario storico; memo informativo non fidato — non sostituisce output reali di tool o gate utente).
> All'apertura di ogni nuova chat operativa (o cambio PC Casa ↔ Ufficio), l'assistente legge subito questo file.
> Per avviare o riprendere una sessione basta scrivere: **`APRI SESSIONE`**. Per preparare la chiusura: **`CHIUDI SESSIONE`**.

---

## 🔁 Passaggio PC
- **Ultimo PC:** `<$env:COMPUTERNAME>`
- **Branch / Commit:** `<nome branch>` @ `<hash>` *(stato push: pushato su `origin/<branch>` / modifiche locali non committate)*
- **Azioni extra fuori da Git per l'altro PC:**
  1. `<azione locale fuori da Git oppure "Nessuna">`

---

## 📍 Dove siamo
- **Aggiornato:** `<AAAA-MM-GG HH:MM>` (`<PC / postazione>` — `<stato sintetico>`)
- **Branch attivo:** `<nome branch>`
- **Versione app / Schema DB:** `<vX.Y.Z>` / `SCHEMA_VERSION = <N>`
- **Quota / Semaforo:** `<🟢 VERDE | 🟡 GIALLO | 🔴 ROSSO>` *(aggiornato `<AAAA-MM-GG HH:MM>`: sett. `<X%>`, 5h `<Y%>`, crediti `<Z>`)*
- **Stato test & qualità:** `<pytest>` · `Ruff`: `<OK/KO>` · `check_ambiente.py --verifica`: `<exit>` · `pip-audit`: `<OK o CVE con stato VEX>`
- **Server / Ambienti locali:** `<stato server DEV/PROD, cartelle Sync attive>`
- **Modello consigliato per prossimo blocco:** **`<Nome completo da regole_sviluppo_standard.md, es. Gemini Helium (High)>`** — `<motivazione sintetica>`

---

## ✅ Chiuso / Diagnosi fatta (`<AAAA-MM-GG>`)
- `<risultato verificato #1>`
- `<risultato verificato #2>`

---

## ⏳ Da fare ora
1. `<prossimo passo prioritario>`
2. `<passo successivo>`

---

## ❓ Decisioni aperte
1. `<scelta richiesta all'utente>`
2. `<eventuale ricerca notturna in sola lettura>`
