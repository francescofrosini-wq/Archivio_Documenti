"""Test di accettazione del revisore esterno - Blocco G3 (governance: limiti dei lucchetti e ricevute).

Autore: RUOLO REVISORE (chat separata, Claude Opus High), 2027-01-01.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test errato
si ferma e chiede all'utente.

Decisioni utente (2027-01-01): G3 "solo documenti" (nessuna modifica a .agents/); STATO_CORRENTE.md e note
"Promemoria:" RESTANO sotto AUTORIZZO (si allinea la regola scritta al lucchetto); impronte delle ricevute
controllate a mano dal revisore, script automatico solo come promemoria.

Criteri d'ufficio:
  A. In regole_sviluppo_standard.md esiste una sezione (titolo con "Lucchetti") sui lucchetti automatici
     .agents/ che li dichiara "rete di sicurezza", non barriera, ed elenca i 5 limiti noti: aggiramento in due
     passi (script in scratch poi eseguito, codice passato da tastiera/stdin), script Python su file non
     ispezionati, audit riconosciuto solo dalle parole, hook fail-open, subagent figli non verificati.
  B. La stessa sezione contiene i divieti che coprono i limiti: script in scratch solo di sola lettura;
     vietato il passaggio in due passi per scrivere; vietato descrivere un audit con parole neutre per
     evitare la soglia; se un lucchetto va in errore/timeout l'agente si ferma e avvisa.
  C. Nessun documento di regole presenta piu' STATO_CORRENTE.md o le note Promemoria come eccezioni "senza
     AUTORIZZO" (l'obbligo va scritto in una riga/frase a parte, non nella riga delle eccezioni); ogni riga
     che chiede di aggiornare/correggere/compilare STATO_CORRENTE.md o i promemoria cita AUTORIZZO; il
     lucchetto reale si comporta cosi' (blocca senza AUTORIZZO, passa con AUTORIZZO, revisore sempre bloccato).
  D. Esiste docs/governance/template_ricevuta_revisione.md con le voci fisse; le regole di rilascio (sez.
     Flusso test del revisore) rendono obbligatoria la ricevuta verde con impronte corrispondenti prima di
     commit/merge, e dicono che una ricevuta superata si marca SOSPESA senza cancellarla; GLOBAL_GEMINI.md
     lo richiama in una riga.
  E. GLOBAL_GEMINI.md: Governance-Version >= 2027-01-01.4, compatto (<= 50 righe, <= 9000 byte), rimanda alla
     sezione Lucchetti e cita la "rete di sicurezza"; docs/idee_e_promemoria.md contiene il promemoria dello
     script verifica_ricevuta.
Verificati a mano nella ricevuta (non come test permanente): .agents/ invariato rispetto a 58aeff6;
STATO_CORRENTE.md annota la copia di GLOBAL_GEMINI.md v2027-01-01.4 su entrambi i PC.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
ROOT = str(PROJECT_ROOT)
AGENTS_DIR = PROJECT_ROOT / ".agents"
GOV = PROJECT_ROOT / "docs" / "governance"
GLOBAL = GOV / "GLOBAL_GEMINI.md"
REGOLE = GOV / "regole_sviluppo_standard.md"
FLUSSO = GOV / "flusso_rilascio_e_sessioni.md"
TEMPLATE_RIC = GOV / "template_ricevuta_revisione.md"
IDEE = PROJECT_ROOT / "docs" / "idee_e_promemoria.md"
# Documenti di regole in cui non devono restare deroghe su STATO_CORRENTE.md / promemoria.
DOCS_REGOLE = sorted(GOV.glob("*.md")) + [PROJECT_ROOT / "AGENTS.md", PROJECT_ROOT / "GEMINI.md"]

_NOMI_SOTTO_AUTORIZZO = re.compile(r"STATO_CORRENTE|idee_e_promemoria|specifica_\*?|Promemoria( per [^:`]*)?:")
# Per il controllo riga-per-riga C3 si escludono le specifiche (troppi falsi allarmi su righe di processo).
_NOMI_C3 = re.compile(r"STATO_CORRENTE|idee_e_promemoria|Promemoria( per [^:`]*)?:")
_VERBI_AGGIORNA = re.compile(r"aggiorn|correg|compil|append", re.IGNORECASE)
_DIVIETO_REVISORE = re.compile(r"\*\*Non\*\*\s+scrive|non scrive\s+`?STATO_CORRENTE", re.IGNORECASE)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _plain(text: str) -> str:
    """Testo minuscolo senza grassetti/backtick, per cercare frasi senza dipendere dalla formattazione."""
    return re.sub(r"[*`]", "", text).lower()


def _section(text: str, heading_re: str) -> str:
    """Restituisce la sezione Markdown il cui titolo corrisponde a heading_re (fino al titolo di pari livello)."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s", line)
        if m and re.search(heading_re, line, re.IGNORECASE):
            level = len(m.group(1))
            out = [line]
            for nxt in lines[i + 1:]:
                m2 = re.match(r"^(#{1,6})\s", nxt)
                if m2 and len(m2.group(1)) <= level:
                    break
                out.append(nxt)
            return "\n".join(out)
    return ""


def _sez_lucchetti() -> str:
    sez = _section(_read(REGOLE), r"lucchett")
    assert sez, "Manca in regole_sviluppo_standard.md una sezione con titolo 'Lucchetti automatici (.agents/)'."
    return _plain(sez)


# --------------------------------------------------------------------------------------------------------------
# A. Limiti dichiarati
# --------------------------------------------------------------------------------------------------------------

def test_A1_sezione_lucchetti_cita_cartella_agents():
    assert ".agents" in _sez_lucchetti(), "La sezione Lucchetti deve indicare la cartella .agents/."


def test_A2_rete_di_sicurezza_non_barriera():
    sez = _sez_lucchetti()
    assert "rete di sicurezza" in sez, "Manca la frase 'rete di sicurezza'."
    assert "barriera" in sez, "Manca la precisazione che i lucchetti non sono una barriera contro aggiramenti."


_LIMITI = [
    ("aggiramento in due passi", r"due passi"),
    ("script scritto in scratch e poi eseguito", r"scratch"),
    ("codice passato da tastiera / stdin", r"stdin|python -|tastiera"),
    ("script Python su file non ispezionati",
     r"script[^\n]{0,160}non (vengono |sono )?(ispezionat|lett|analizzat|esaminat)"
     r"|non (vengono |sono )?(ispezionat|lett|analizzat|esaminat)[^\n]{0,160}script"),
    ("audit riconosciuto solo dalle parole", r"parol"),
    ("hook fail-open", r"fail-open"),
    ("subagent figli non verificati", r"(subagent|chat figli|chat secondari)[^\n]{0,200}non verificab"
     r"|non verificab[^\n]{0,200}(subagent|chat figli|chat secondari)"),
]


@pytest.mark.parametrize("nome,pattern", _LIMITI, ids=[x[0] for x in _LIMITI])
def test_A3_limiti_noti_elencati(nome: str, pattern: str):
    assert re.search(pattern, _sez_lucchetti()), f"Limite non dichiarato nella sezione Lucchetti: {nome}."


# --------------------------------------------------------------------------------------------------------------
# B. Divieti che coprono i limiti
# --------------------------------------------------------------------------------------------------------------

_DIVIETI = [
    ("script in scratch solo di sola lettura", r"scratch[\s\S]{0,200}sola lettura|sola lettura[\s\S]{0,200}scratch"),
    ("vietato il passaggio in due passi per scrivere", r"vietat[\s\S]{0,200}due passi|due passi[\s\S]{0,200}vietat"),
    ("vietato descrivere un audit con parole neutre",
     r"parole neutre|(eludere|aggirare|evitare) la soglia"),
    ("se il lucchetto va in errore l'agente si ferma",
     r"(errore|fail-open|timeout)[\s\S]{0,250}(si ferma|fermarsi|fermati)"),
    ("e avvisa l'utente", r"(si ferma|fermarsi|fermati)[\s\S]{0,200}(avvis|segnal)"),
]


@pytest.mark.parametrize("nome,pattern", _DIVIETI, ids=[x[0] for x in _DIVIETI])
def test_B_divieti_presenti(nome: str, pattern: str):
    assert re.search(pattern, _sez_lucchetti()), f"Divieto mancante nella sezione Lucchetti: {nome}."


# --------------------------------------------------------------------------------------------------------------
# C. STATO_CORRENTE.md e promemoria sotto AUTORIZZO (regola scritta = lucchetto reale)
# --------------------------------------------------------------------------------------------------------------

def test_C1_nessuna_deroga_senza_autorizzo_su_stato_e_promemoria():
    offending = []
    for doc in DOCS_REGOLE:
        for n, line in enumerate(_read(doc).splitlines(), 1):
            if re.search(r"senza\s+\**`?AUTORIZZO", line) and _NOMI_SOTTO_AUTORIZZO.search(line):
                offending.append(f"{doc.name}:{n}")
    assert not offending, (
        "Righe di eccezione 'senza AUTORIZZO' che citano ancora STATO_CORRENTE.md o i promemoria "
        f"(spostare l'obbligo AUTORIZZO in una riga a parte): {offending}"
    )


def test_C2_sezione_eccezioni_regole_senza_stato_e_promemoria():
    sez = _section(_read(REGOLE), r"eccezion")
    if not sez:
        return
    trovati = [nome for nome in ("STATO_CORRENTE", "idee_e_promemoria", "specifica_") if nome in sez]
    assert not trovati, f"La sezione Eccezioni di regole_sviluppo_standard.md cita ancora: {trovati}."


def test_C3_ogni_aggiornamento_di_stato_o_promemoria_cita_autorizzo():
    offending = []
    for doc in DOCS_REGOLE:
        for n, line in enumerate(_read(doc).splitlines(), 1):
            if not _NOMI_C3.search(line) or not _VERBI_AGGIORNA.search(line):
                continue
            if _DIVIETO_REVISORE.search(line):
                continue
            if "AUTORIZZO" not in line:
                offending.append(f"{doc.name}:{n}")
    assert not offending, (
        "Righe che chiedono di aggiornare/correggere STATO_CORRENTE.md o i promemoria senza citare AUTORIZZO: "
        f"{offending}"
    )


_META = "\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nThe current local time is: 2027-01-01T17:00:00+01:00.\n</ADDITIONAL_METADATA>"


def _wrap(text: str) -> str:
    return "<USER_REQUEST>\n" + text + _META


def _pre_write(tmp_path: Path, target: Path, last: str, *, reviewer: bool = False) -> str:
    first = "RUOLO REVISORE\nverifica" if reviewer else "APRI SESSIONE"
    tpath = tmp_path / "transcript_full.jsonl"
    events = [
        {"type": "USER_INPUT", "content": _wrap(first)},
        {"type": "PLANNER_RESPONSE", "model": "gemini-helium-high", "tool_calls": []},
    ]
    tpath.write_text("\n".join(json.dumps(ev) for ev in events) + "\n", encoding="utf-8")
    payload = {
        "toolCall": {"id": "t1", "name": "write_file", "args": {"Path": str(target)}},
        "workspacePaths": [ROOT],
        "transcriptPath": str(tpath),
        "artifactDirectoryPath": str(tmp_path / "brain" / "conv-test"),
        "modelName": "gemini-helium-high",
        "lastUserInput": last,
        "hookEventName": "PreToolUse",
        "cwd": ROOT,
    }
    proc = subprocess.run(
        [sys.executable, "-B", "hook_pre_tool_use.py"],
        cwd=str(AGENTS_DIR),
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    res = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return str(res.get("decision") or "allow")


_BERSAGLI = [PROJECT_ROOT / "STATO_CORRENTE.md", PROJECT_ROOT / "docs" / "idee_e_promemoria.md"]


@pytest.mark.parametrize("target", _BERSAGLI, ids=[p.name for p in _BERSAGLI])
def test_C4_lucchetto_blocca_senza_autorizzo(tmp_path: Path, target: Path):
    last = _wrap("Promemoria: ricordami di controllare il backup")
    assert _pre_write(tmp_path, target, last) == "deny"


@pytest.mark.parametrize("target", _BERSAGLI, ids=[p.name for p in _BERSAGLI])
def test_C5_lucchetto_passa_con_autorizzo(tmp_path: Path, target: Path):
    assert _pre_write(tmp_path, target, _wrap("AUTORIZZO\naggiorna la lavagna")) == "allow"


@pytest.mark.parametrize("target", _BERSAGLI, ids=[p.name for p in _BERSAGLI])
def test_C6_revisore_sempre_bloccato(tmp_path: Path, target: Path):
    assert _pre_write(tmp_path, target, _wrap("AUTORIZZO"), reviewer=True) == "deny"


# --------------------------------------------------------------------------------------------------------------
# D. Ricevuta di revisione obbligatoria
# --------------------------------------------------------------------------------------------------------------

_VOCI_RICEVUTA = [
    "data", "pc", "revisore", "modello", "branch", "esito", "controlli", "verificato", "non verificato",
    "non verificabile da qui", "limiti", "impront", "sha-256", "via libera",
]


def test_D1_template_ricevuta_con_voci_fisse():
    assert TEMPLATE_RIC.is_file(), "Manca docs/governance/template_ricevuta_revisione.md."
    testo = _read(TEMPLATE_RIC)
    assert len(testo.splitlines()) <= 400, "Il modello di ricevuta supera 400 righe."
    plain = _plain(testo)
    mancanti = [v for v in _VOCI_RICEVUTA if v not in plain]
    assert not mancanti, f"Voci mancanti nel modello di ricevuta: {mancanti}"


def _sez_flusso_revisore() -> tuple[str, str]:
    raw = _section(_read(FLUSSO), r"flusso test del revisore|fermate obbligatorie")
    assert raw, "Manca in flusso_rilascio_e_sessioni.md la sezione 'Flusso Test del Revisore'."
    return raw, _plain(raw)


def test_D2_flusso_rimanda_al_template():
    raw, _ = _sez_flusso_revisore()
    assert "template_ricevuta_revisione.md" in raw, "La sezione Flusso Test del Revisore non rimanda al modello."


def test_D3_ricevuta_verde_obbligatoria_prima_di_commit():
    _, sez = _sez_flusso_revisore()
    assert re.search(
        r"(commit|merge)[\s\S]{0,200}ricevuta[\s\S]{0,120}verde|ricevuta[\s\S]{0,120}verde[\s\S]{0,200}(commit|merge)",
        sez,
    ), "Manca la regola: niente commit/merge senza ricevuta verde."


def test_D4_impronte_corrispondenti():
    _, sez = _sez_flusso_revisore()
    assert re.search(r"impront[\s\S]{0,200}(corrispond|coincid|uguali|invariat)", sez), (
        "Manca la regola: le impronte della ricevuta devono corrispondere ai file."
    )


def test_D5_ricevuta_superata_sospesa_non_cancellata():
    _, sez = _sez_flusso_revisore()
    assert "sospesa" in sez, "Manca la regola: ricevuta superata marcata SOSPESA."
    assert re.search(r"non (si |va |viene )?cancell|mai cancell|senza cancell", sez), (
        "Manca la regola: la ricevuta superata non si cancella."
    )


def test_D6_global_richiama_ricevuta_obbligatoria():
    righe = [ln for ln in _plain(_read(GLOBAL)).splitlines()
             if "ricevuta" in ln and "verde" in ln and re.search(r"commit|merge", ln)]
    assert righe, "GLOBAL_GEMINI.md non richiama la ricevuta verde obbligatoria prima di commit/merge."


# --------------------------------------------------------------------------------------------------------------
# E. Versione, compattezza, rimandi e promemoria
# --------------------------------------------------------------------------------------------------------------

def test_E1_governance_version_almeno_2027_01_01_4():
    m = re.search(r"Governance-Version:\**\s*`?(\d{4})-(\d{2})-(\d{2})\.(\d+)", _read(GLOBAL))
    assert m, "Governance-Version non trovata in GLOBAL_GEMINI.md."
    assert tuple(int(x) for x in m.groups()) >= (2027, 1, 1, 4), f"Versione troppo vecchia: {m.group(0)}"


def test_E2_global_compatto():
    testo = _read(GLOBAL)
    assert len(testo.splitlines()) <= 50, f"GLOBAL_GEMINI.md troppo lungo: {len(testo.splitlines())} righe (max 50)."
    assert len(testo.encode("utf-8")) <= 9000, f"GLOBAL_GEMINI.md troppo pesante: {len(testo.encode('utf-8'))} byte."


def test_E3_global_rimanda_ai_lucchetti():
    testo = _read(GLOBAL)
    righe = [ln for ln in testo.splitlines() if "ucchett" in ln.lower() and "regole_sviluppo_standard.md" in ln]
    assert righe, "GLOBAL_GEMINI.md non ha una riga sui Lucchetti che rimanda a regole_sviluppo_standard.md."
    assert "rete di sicurezza" in _plain(testo), "GLOBAL_GEMINI.md non cita la 'rete di sicurezza'."


def test_E4_promemoria_script_verifica_ricevuta():
    assert "verifica_ricevuta" in _read(IDEE), "Manca in docs/idee_e_promemoria.md il promemoria verifica_ricevuta."
