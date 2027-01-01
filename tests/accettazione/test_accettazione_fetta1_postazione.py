"""Test di accettazione del revisore esterno - Fetta 1 postazione e kit emergenza.

Autore: RUOLO REVISORE (chat separata, Gemini Helium High), 2027-01-01.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test errato
si ferma e chiede all'utente.

Criteri d'ufficio approvati dall'utente (2027-01-01):
  F1. Archivio_BackOffice pulito (cruscotto_officina.html in .gitignore e tolto dal tracciamento Git):
      verificato nella chat di lavoro di Archivio_BackOffice (repo esterno, non testabile da questa suite).
  F2. dev/kit_emergenza_pc/02_ricostruisci_progetti.bat include tutti e 3 i progetti attivi
      (Archivio_Documenti, Archivio_BackOffice, Rapportini) sul branch 'main' (via 'sviluppo-v0'),
      mantenendo modalita' online GitHub e offline .bundle/wheelhouse.
  F3. dev/inizia_sessione.bat e dev/chiudi_sessione.bat gestiscono esplicitamente exit code 25
      (controllo automatico pre-commit non attivo) con causa esatta e rimedio pronto
      (controllo_commit.py --installa / --write), restando bloccanti (PC NON PRONTO / NON SPEGNERE)
      e senza confonderlo con exit 15 (BLOCCO GOVERNANCE).
  F4. dev/check_ambiente.py rileva Inno Setup 6 anche senza voce nel Registro Windows (es. installazione
      per utente in %LOCALAPPDATA%\\Programs\\Inno Setup 6), ricavando la versione reale (es. da whatsnew.htm
      o metadata installati, non solo '6' per evitare falsi allarmi con compare_versions contro '6.7.3').
  F5. Script .bat coinvolti puliti (niente BOM, niente LF nudi, sicurezza batch rispettata).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
INIZIA = PROJECT_ROOT / "dev" / "inizia_sessione.bat"
CHIUDI = PROJECT_ROOT / "dev" / "chiudi_sessione.bat"
RICOSTRUISCI = PROJECT_ROOT / "dev" / "kit_emergenza_pc" / "02_ricostruisci_progetti.bat"
CHECK_AMB = PROJECT_ROOT / "dev" / "check_ambiente.py"

if str(PROJECT_ROOT / "dev") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "dev"))

import check_ambiente  # noqa: E402

_LABEL_RE = re.compile(r"^\s*:(\w+)\s*$")
_CLONE_CALL_RE = re.compile(
    r'^\s*call\s+:CLONE_AND_SETUP\s+"([^"]+)"\s+"([^"]+)"\s+"([^"]+)"',
    re.IGNORECASE,
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _active_lines(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.upper().startswith("REM ") or s.upper() == "REM" or s.startswith("::"):
            continue
        out.append(line)
    return out


def _label_block(text: str, label: str) -> list[str]:
    """Righe del blocco batch che inizia con :label, fino all'etichetta successiva (esclusa)."""
    out: list[str] = []
    inside = False
    for line in text.splitlines():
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
# F2. Ricostruzione PC: 3 progetti su 'main', online e offline
# --------------------------------------------------------------------------------------------------------------

def _clone_entries() -> list[tuple[str, str, str]]:
    entries: list[tuple[str, str, str]] = []
    for line in _active_lines(_read(RICOSTRUISCI)):
        m = _CLONE_CALL_RE.match(line)
        if m:
            entries.append((m.group(1), m.group(2), m.group(3)))
    return entries


def test_F2a_include_tutti_e_tre_i_progetti():
    by_name = {name: (url, branch) for name, url, branch in _clone_entries()}
    expected = {
        "Archivio_Documenti": "https://github.com/francescofrosini-wq/Archivio_Documenti.git",
        "Archivio_BackOffice": "https://github.com/francescofrosini-wq/Archivio_BackOffice.git",
        "Rapportini": "https://github.com/francescofrosini-wq/Rapportini.git",
    }
    for proj, url in expected.items():
        assert proj in by_name, f"02_ricostruisci_progetti.bat: manca '{proj}'."
        assert by_name[proj][0] == url, f"URL inatteso per {proj}: {by_name[proj][0]!r}"


def test_F2b_tutti_i_progetti_su_branch_main():
    entries = _clone_entries()
    assert len(entries) >= 3, "02_ricostruisci_progetti.bat: attesi almeno 3 progetti."
    wrong = [(n, b) for n, _u, b in entries if b != "main"]
    assert not wrong, f"Tutti i progetti devono usare branch 'main', trovati: {wrong}"
    for line in _active_lines(_read(RICOSTRUISCI)):
        assert "sviluppo-v0" not in line.lower(), f"Riferimento obsoleto a sviluppo-v0: {line!r}"


def test_F2c_supporto_online_e_offline_conservato():
    text = _read(RICOSTRUISCI)
    assert ":CLONE_FROM_BUNDLE" in text
    assert "WHEELHOUSE_DIR" in text
    assert 'clone -b "%PROJ_BRANCH%" "%PROJ_URL%"' in text
    assert 'clone -b "%PROJ_BRANCH%" "%BUNDLE_FILE%"' in text


# --------------------------------------------------------------------------------------------------------------
# F3. Messaggi chiari per exit 25 (pre-commit mancante/non attivo) + rimedio
# --------------------------------------------------------------------------------------------------------------

def _assert_precommit_remedy_text(block_text: str, script_name: str) -> None:
    low = block_text.lower()
    assert "pre-commit" in low, f"{script_name}: il messaggio per exit 25 deve citare 'pre-commit'."
    assert "controllo_commit.py" in low, f"{script_name}: manca il rimedio con controllo_commit.py."
    assert "--installa" in low, f"{script_name}: manca il comando '--installa' nel rimedio."
    assert "--write" in low, f"{script_name}: manca il comando '--write' nel rimedio."


def test_F3a_inizia_gestisce_exit_25_con_causa_e_rimedio():
    text = _read(INIZIA)
    m = re.search(r'if\s+"%ENV_RC%"=="25"\s+goto\s+:?(\w+)', text, re.IGNORECASE)
    assert m, "inizia_sessione.bat: manca la gestione dedicata per ENV_RC == 25."
    label = m.group(1)
    assert label.upper() != "ERR_GOVERNANCE", "exit 25 non deve saltare al blocco ERR_GOVERNANCE."
    block = _label_block(text, label)
    assert block, f"inizia_sessione.bat: blocco :{label} non trovato."
    _assert_precommit_remedy_text("\n".join(block), "inizia_sessione.bat")
    ultimo = _last_command(block)
    assert re.match(r"goto\s+:?END_ERR\b", ultimo, re.IGNORECASE), (
        f"inizia_sessione.bat: :{label} deve chiudersi con 'goto :END_ERR' (PC NON PRONTO). Trovato: {ultimo!r}"
    )


def test_F3b_inizia_mantiene_exit_15_governance_distinto():
    text = _read(INIZIA)
    assert re.search(r'if\s+"%ENV_RC%"=="15"\s+goto\s+:?ERR_GOVERNANCE\b', text, re.IGNORECASE), (
        "inizia_sessione.bat: exit 15 deve continuare a saltare a :ERR_GOVERNANCE."
    )


def test_F3c_chiudi_gestisce_exit_25_senza_blocco_governance():
    text = _read(CHIUDI)
    run_gov = "\n".join(_label_block(text, "RUN_GOV_CHECK"))
    assert run_gov, "chiudi_sessione.bat: blocco :RUN_GOV_CHECK non trovato."

    m_goto = re.search(r'if\s+"%ENV_RC%"=="25"\s+goto\s+:?(\w+)', run_gov, re.IGNORECASE)
    if m_goto:
        handler_lines = _label_block(text, m_goto.group(1))
        assert handler_lines, f"chiudi_sessione.bat: blocco :{m_goto.group(1)} non trovato."
        handler_text = "\n".join(handler_lines)
        pos_25 = m_goto.start()
    else:
        idx = run_gov.find('"%ENV_RC%"=="25"')
        assert idx >= 0, "chiudi_sessione.bat: manca la gestione dedicata di ENV_RC == 25 in :RUN_GOV_CHECK."
        handler_text = run_gov[idx:]
        pos_25 = idx

    pos_gov_err = run_gov.find("[BLOCCO GOVERNANCE]")
    assert pos_gov_err < 0 or pos_25 < pos_gov_err, (
        "chiudi_sessione.bat: exit 25 va gestito PRIMA del messaggio '[BLOCCO GOVERNANCE]'."
    )
    assert "BLOCCO GOVERNANCE" not in handler_text.upper(), (
        "chiudi_sessione.bat: exit 25 non deve stampare '[BLOCCO GOVERNANCE]'."
    )
    _assert_precommit_remedy_text(handler_text, "chiudi_sessione.bat")
    assert 'set "GOV_OK=0"' in handler_text, "chiudi_sessione.bat: exit 25 deve azzerare GOV_OK."
    assert 'set "HAS_CRITICAL_ERR=1"' in handler_text, (
        "chiudi_sessione.bat: exit 25 deve impostare HAS_CRITICAL_ERR=1 (esito NON SPEGNERE)."
    )


# --------------------------------------------------------------------------------------------------------------
# F4. Rilevamento Inno Setup 6 anche senza voce nel Registro Windows
# --------------------------------------------------------------------------------------------------------------

_WHATSNEW_SAMPLE = (
    "<!DOCTYPE html><html><head><title>Inno Setup 6 Revision History</title></head>"
    '<body><details open=""><summary>Inno Setup 6.7</summary>'
    '<p><a name="6.7.3"></a><span class="ver">6.7.3 </span><span class="date">(2026-05-26)</span></p>'
    "</details></body></html>"
)


def _isolate_inno_env(monkeypatch, tmp_path: Path, local_app: Path | None = None) -> None:
    empty_pf = tmp_path / "empty_pf"
    empty_pf.mkdir(exist_ok=True)
    monkeypatch.setattr(check_ambiente, "detect_registry_versions", lambda: [])
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setenv("PROGRAMFILES", str(empty_pf))
    monkeypatch.setenv("PROGRAMFILES(X86)", str(empty_pf))
    monkeypatch.setenv("LOCALAPPDATA", str(local_app if local_app is not None else empty_pf))


def test_F4a_rileva_inno_setup_da_cartella_locale_senza_registro(monkeypatch, tmp_path: Path):
    local_app = tmp_path / "local"
    inno_dir = local_app / "Programs" / "Inno Setup 6"
    inno_dir.mkdir(parents=True)
    (inno_dir / "ISCC.exe").write_bytes(b"stub")
    (inno_dir / "whatsnew.htm").write_text(_WHATSNEW_SAMPLE, encoding="utf-8")
    _isolate_inno_env(monkeypatch, tmp_path, local_app=local_app)

    ver = check_ambiente.collect_local_environment()["software"]["inno_setup"]["version"]
    assert ver == "6.7.3", f"Attesa versione reale '6.7.3' da installazione locale Inno Setup 6, ottenuto: {ver!r}"


def test_F4b_inno_setup_da_registro_resta_prioritario(monkeypatch, tmp_path: Path):
    _isolate_inno_env(monkeypatch, tmp_path)
    monkeypatch.setattr(
        check_ambiente,
        "detect_registry_versions",
        lambda: [("Inno Setup version 6.5.2", "6.5.2")],
    )
    ver = check_ambiente.collect_local_environment()["software"]["inno_setup"]["version"]
    assert ver == "6.5.2"


def test_F4c_inno_setup_assente_resta_vuoto(monkeypatch, tmp_path: Path):
    _isolate_inno_env(monkeypatch, tmp_path)
    ver = check_ambiente.collect_local_environment()["software"]["inno_setup"]["version"]
    assert ver == ""


def test_F4d_inno_setup_reale_su_pc_se_installato():
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    ]
    if not any(str(p.parent) != "." and p.is_file() for p in candidates):
        return
    ver = check_ambiente.collect_local_environment()["software"]["inno_setup"]["version"]
    assert re.match(r"^\d+\.\d+(?:\.\d+)*$", ver), (
        f"Inno Setup 6 presente su questo PC ma versione non rilevata correttamente: {ver!r}"
    )


# --------------------------------------------------------------------------------------------------------------
# F5. Pulizia fine riga e assenza BOM negli script .bat della Fetta 1
# --------------------------------------------------------------------------------------------------------------

def test_F5a_batch_fetta1_senza_bom_e_con_crlf():
    for path in (INIZIA, CHIUDI, RICOSTRUISCI):
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"{path.name}: BOM UTF-8 non ammesso."
        for idx, b in enumerate(raw):
            if b == 0x0A and (idx == 0 or raw[idx - 1] != 0x0D):
                raise AssertionError(f"{path.name}: fine riga LF nudo rilevato (richiesto CRLF).")
