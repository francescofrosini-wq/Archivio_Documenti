"""Test di accettazione del revisore esterno - Blocco R1 micro (cambio postazione senza sorprese).

Autore: RUOLO REVISORE (chat separata, Claude Opus High), 2027-01-01.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test errato
si ferma e chiede all'utente.

Problema verificato nel codice (dev/inizia_sessione.bat, etichetta LOCAL_DIRTY): con modifiche locali non
salvate l'icona di arrivo NON scarica il lavoro dell'altro PC ma prosegue e stampa comunque "PC ALLINEATO E
PRONTO". Causa tipica: STATO_CORRENTE.md lasciato "pendente" dopo ogni commit + push, come prescritto dalle regole.

Criteri d'ufficio (decisione utente 2027-01-01: strada A "kit postazione", questo micro-fix va fatto subito):
  M1. Arrivo: se ci sono modifiche locali non salvate, l'icona si ferma con un messaggio rosso "PC NON PRONTO"
      (mai "PRONTO" su codice non aggiornato). Anche l'uscita di errore generale mostra "PC NON PRONTO".
  M2. Partenza: l'icona di chiusura controlla sia i file non salvati (git status --porcelain) sia i commit non
      inviati (@{u}) e chiude con "PUOI SPEGNERE" oppure "NON SPEGNERE".
  M2bis. (aggiunto 18:05 dopo verifica a mano: l'icona riscriveva file tracciati da Git e quindi non poteva mai
      dire "PUOI SPEGNERE") L'icona di chiusura non scrive file tracciati da Git: non lancia la fotografia delle
      versioni (--snapshot / --aggiorna-lock), non lancia report_tempi_risorse.py e non usa --write; la regola
      scritta in regole_sviluppo_standard.md non elenca piu' questi comandi come eccezione del doppio clic.
  M3. Regole scritte: dopo ogni commit + push la lavagna STATO_CORRENTE.md viene aggiornata (con AUTORIZZO) e
      salvata SUBITO con un proprio commit + push; nessun documento dice piu' che resta "pendente" o che va
      "nel commit successivo". Vale per GLOBAL_GEMINI.md, regole_sviluppo_standard.md e
      flusso_rilascio_e_sessioni.md.
Verificato a mano nella ricevuta: che "PUOI SPEGNERE" sia raggiungibile solo con tutto salvato e inviato.
"""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
INIZIA = PROJECT_ROOT / "dev" / "inizia_sessione.bat"
CHIUDI = PROJECT_ROOT / "dev" / "chiudi_sessione.bat"
GOV = PROJECT_ROOT / "docs" / "governance"
GLOBAL = GOV / "GLOBAL_GEMINI.md"
REGOLE = GOV / "regole_sviluppo_standard.md"
FLUSSO = GOV / "flusso_rilascio_e_sessioni.md"
DOCS_REGOLE = sorted(GOV.glob("*.md")) + [PROJECT_ROOT / "AGENTS.md", PROJECT_ROOT / "GEMINI.md"]

_LABEL_RE = re.compile(r"^\s*:(\w+)\s*$")
_PENDENTE_RE = re.compile(r"\bpendent[ei]\b", re.IGNORECASE)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _label_block(text: str, label: str) -> list[str]:
    """Righe del blocco batch che inizia con :label, fino all'etichetta successiva (esclusa)."""
    lines = text.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        m = _LABEL_RE.match(line)
        if m:
            if inside:
                break
            if m.group(1).upper() == label.upper():
                inside = True
            continue
        if inside:
            out.append(line)
    return out


def _last_command(block: list[str]) -> str:
    for line in reversed(block):
        s = line.strip()
        if s and not s.upper().startswith("REM") and not s.startswith("::"):
            return s
    return ""


# --------------------------------------------------------------------------------------------------------------
# M1. Arrivo: mai "PRONTO" con modifiche locali non salvate
# --------------------------------------------------------------------------------------------------------------

def _dirty_label() -> str:
    m = re.search(r"if\s+defined\s+DIRTY\s+goto\s+:?(\w+)", _read(INIZIA), re.IGNORECASE)
    assert m, "inizia_sessione.bat: manca il salto 'if defined DIRTY goto :...' per le modifiche locali."
    return m.group(1)


def test_M1a_modifiche_locali_non_proseguono_verso_pronto():
    testo = _read(INIZIA)
    label = _dirty_label()
    block = _label_block(testo, label)
    assert block, f"inizia_sessione.bat: blocco :{label} non trovato."
    ultimo = _last_command(block)
    m = re.match(r"goto\s+:?(\w+)", ultimo, re.IGNORECASE)
    assert m, (
        f"inizia_sessione.bat: il blocco :{label} (modifiche locali) non termina con un 'goto' e prosegue "
        f"nel blocco successivo fino a 'PRONTO'. Ultima riga: {ultimo!r}"
    )
    destinazione = m.group(1)
    assert destinazione.upper() != "AFTER_PULL", "Con modifiche locali non si deve proseguire verso AFTER_PULL."
    dest_block = "\n".join(_label_block(testo, destinazione))
    end_err = "\n".join(_label_block(testo, "END_ERR"))
    assert "NON PRONTO" in dest_block.upper() or (
        re.search(r"goto\s+:?END_ERR", dest_block, re.IGNORECASE) and "NON PRONTO" in end_err.upper()
    ) or (destinazione.upper() == "END_ERR" and "NON PRONTO" in end_err.upper()), (
        f"Il percorso da :{label} deve mostrare il messaggio rosso 'PC NON PRONTO'."
    )


def test_M1b_uscita_errore_mostra_pc_non_pronto():
    end_err = "\n".join(_label_block(_read(INIZIA), "END_ERR"))
    assert end_err, "inizia_sessione.bat: manca il blocco :END_ERR."
    assert "PC NON PRONTO" in end_err.upper(), "inizia_sessione.bat: :END_ERR deve mostrare 'PC NON PRONTO'."


def test_M1c_pronto_non_dentro_il_blocco_modifiche_locali():
    block = "\n".join(_label_block(_read(INIZIA), _dirty_label())).upper()
    assert "ALLINEATO E PRONTO" not in block, "Il blocco delle modifiche locali non puo' dichiarare il PC pronto."


# --------------------------------------------------------------------------------------------------------------
# M2. Partenza: "PUOI SPEGNERE" / "NON SPEGNERE"
# --------------------------------------------------------------------------------------------------------------

def test_M2a_chiusura_controlla_file_non_salvati_e_commit_non_inviati():
    testo = _read(CHIUDI)
    assert re.search(r"status\s+--porcelain", testo), "chiudi_sessione.bat: manca il controllo dei file non salvati."
    assert "@{u}" in testo, "chiudi_sessione.bat: manca il controllo dei commit non inviati a GitHub."


def test_M2b_chiusura_ha_esito_puoi_o_non_spegnere():
    testo = _read(CHIUDI).upper()
    assert "PUOI SPEGNERE" in testo, "chiudi_sessione.bat: manca l'esito verde 'PUOI SPEGNERE'."
    assert "NON SPEGNERE" in testo, "chiudi_sessione.bat: manca l'esito rosso 'NON SPEGNERE'."


_VIETATI_IN_CHIUSURA = ("--snapshot", "--aggiorna-lock", "report_tempi_risorse", "--write")


def test_M2c_chiusura_non_scrive_file_tracciati():
    offending = []
    for n, line in enumerate(_read(CHIUDI).splitlines(), 1):
        s = line.strip()
        if not s or s.upper().startswith("REM") or s.startswith("::") or s.lower().startswith("echo"):
            continue
        trovati = [v for v in _VIETATI_IN_CHIUSURA if v in s]
        if trovati:
            offending.append(f"riga {n}: {trovati}")
    assert not offending, (
        "chiudi_sessione.bat lancia ancora comandi che riscrivono file tracciati da Git (poi direbbe sempre "
        f"'NON SPEGNERE'): {offending}"
    )


def test_M2d_regola_doppio_clic_senza_comandi_che_scrivono():
    offending = []
    for n, line in enumerate(_read(REGOLE).splitlines(), 1):
        if "chiudi_sessione.bat" not in line:
            continue
        trovati = [v for v in ("--snapshot", "--aggiorna-lock", "report_tempi_risorse") if v in line]
        if trovati:
            offending.append(f"riga {n}: {trovati}")
    assert not offending, (
        "regole_sviluppo_standard.md elenca ancora comandi che scrivono file tracciati tra quelli lanciati da "
        f"chiudi_sessione.bat: {offending}"
    )


# --------------------------------------------------------------------------------------------------------------
# M3. Regole scritte: lavagna salvata subito, mai "pendente"
# --------------------------------------------------------------------------------------------------------------

def test_M3a_nessuna_lavagna_pendente_nei_documenti():
    offending = []
    for doc in DOCS_REGOLE:
        for n, line in enumerate(_read(doc).splitlines(), 1):
            if "commit successivo" in line.lower():
                offending.append(f"{doc.name}:{n} (commit successivo)")
            elif "STATO_CORRENTE" in line and _PENDENTE_RE.search(line):
                offending.append(f"{doc.name}:{n} (pendente)")
    assert not offending, f"Documenti che lasciano ancora la lavagna in sospeso: {offending}"


def _riga_lavagna_salvata_subito(path: Path) -> bool:
    for line in _read(path).splitlines():
        idx = line.find("STATO_CORRENTE")
        if idx < 0 or "AUTORIZZO" not in line or "push" not in line.lower():
            continue
        dopo = line[idx:].lower()
        if re.search(r"\bcommit\b", dopo) and "push" in dopo and "successivo" not in dopo:
            return True
    return False


def test_M3b_global_lavagna_salvata_subito():
    assert _riga_lavagna_salvata_subito(GLOBAL), (
        "GLOBAL_GEMINI.md: manca la riga che dice di salvare STATO_CORRENTE.md (con AUTORIZZO) con un proprio "
        "commit + push subito dopo il commit + push del lavoro."
    )


def test_M3c_regole_lavagna_salvata_subito():
    assert _riga_lavagna_salvata_subito(REGOLE), "regole_sviluppo_standard.md: manca la regola della lavagna salvata subito."


def test_M3d_flusso_lavagna_salvata_subito():
    assert _riga_lavagna_salvata_subito(FLUSSO), "flusso_rilascio_e_sessioni.md: manca la regola della lavagna salvata subito."
