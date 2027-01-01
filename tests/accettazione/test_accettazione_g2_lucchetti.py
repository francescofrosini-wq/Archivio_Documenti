"""Test di accettazione del revisore esterno — Blocco G2 (lucchetti automatici `.agents/`).

Autore: RUOLO REVISORE (chat separata, Claude Opus High — XHigh non disponibile per Claude), 2027-01-01.
Regola (GLOBAL_GEMINI.md Sez. 3, flusso_rilascio_e_sessioni.md Sez. 4.3): chi sviluppa implementa finche'
questi test sono verdi SENZA modificarli. Se ritiene un test errato, si ferma e chiede all'utente.

Criteri d'ufficio verificati (contratto pubblico degli hook: JSON su stdin -> JSON su stdout):
  A. Gli script di sola diagnosi nella cartella `scratch/` della chat sono ammessi senza AUTORIZZO
     (eccezione sola-diagnosi di GLOBAL_GEMINI.md Sez. 2), solo dentro `artifactDirectoryPath/scratch/`.
  B. La soglia modello High/XHigh vale solo per subagent di verifica/audit (COM-21, sicurezza, revisione),
     non per qualsiasi subagent (browser, ricerca documentazione, immagini).
  C. `SEGUE`, `STOP` e `AUTORIZZO` funzionano anche con il formato reale del messaggio
     (involucro <USER_REQUEST> seguito da blocchi tecnici come <ADDITIONAL_METADATA>).
  D. I comandi terminale che cancellano/spostano file o eseguono codice Python inline/`--write`
     senza AUTORIZZO non passano in silenzio; i comandi di sola lettura restano liberi.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AGENTS_DIR = PROJECT_ROOT / ".agents"
ROOT = str(PROJECT_ROOT)

_META = (
    "\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nThe current local time is: 2027-01-01T15:30:00+01:00.\n"
    "</ADDITIONAL_METADATA>"
)
_META_SETTINGS = (
    _META + "\n<USER_SETTINGS_CHANGE>\nThe user changed setting `Model Selection` from A to B.\n</USER_SETTINGS_CHANGE>"
)


def _wrap(text: str, meta: str = _META) -> str:
    """Riproduce il formato reale dei messaggi utente registrato in transcript_full.jsonl."""
    return "<USER_REQUEST>\n" + text + meta


def _run(script: str, payload: dict) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", script],
        cwd=str(AGENTS_DIR),
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"{script} fallito: {proc.stderr}"
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def _transcript(tmp_path: Path, first_msg: str, model: str) -> str:
    events = [
        {"type": "USER_INPUT", "content": _wrap(first_msg)},
        {"type": "PLANNER_RESPONSE", "model": model, "tool_calls": []},
    ]
    path = tmp_path / "transcript_full.jsonl"
    path.write_text("\n".join(json.dumps(ev) for ev in events) + "\n", encoding="utf-8")
    return str(path)


def _pre_tool(tmp_path: Path, name: str, args: dict, last: str, *, model: str = "gemini-helium-high",
              reviewer: bool = False) -> dict:
    artifact_dir = tmp_path / "brain" / "conv-test"
    first = "RUOLO REVISORE\nverifica" if reviewer else "APRI SESSIONE"
    payload = {
        "toolCall": {"id": "t1", "name": name, "args": args},
        "workspacePaths": [ROOT],
        "transcriptPath": _transcript(tmp_path, first, model),
        "artifactDirectoryPath": str(artifact_dir),
        "modelName": model,
        "lastUserInput": last,
        "hookEventName": "PreToolUse",
        "cwd": ROOT,
    }
    return _run("hook_pre_tool_use.py", payload)


def _decision(res: dict) -> str:
    return str(res.get("decision") or "allow")


# --- A. Cartella scratch della chat (sola diagnosi) -------------------------------------------------


@pytest.mark.parametrize("reviewer", [False, True])
def test_a_scratch_della_chat_ammesso_senza_autorizzo(tmp_path: Path, reviewer: bool) -> None:
    target = str(tmp_path / "brain" / "conv-test" / "scratch" / "diagnosi.py")
    res = _pre_tool(tmp_path, "write_file", {"Path": target}, _wrap("controlla i log"), reviewer=reviewer)
    assert _decision(res) == "allow", res


@pytest.mark.parametrize(
    "target_rel",
    [
        Path("altro") / "scratch" / "x.py",  # cartella 'scratch' qualsiasi, non quella della chat
        Path("brain") / "conv-test" / "scratch" / ".." / ".." / "fuga.py",  # risalita di percorso
        Path("brain") / "conv-test" / "nota.md",  # artifact fuori da scratch/
    ],
)
def test_a_fuori_da_scratch_della_chat_resta_bloccato(tmp_path: Path, target_rel: Path) -> None:
    res = _pre_tool(tmp_path, "write_file", {"Path": str(tmp_path / target_rel)}, _wrap("controlla i log"))
    assert _decision(res) == "deny", res


def test_a_repo_resta_bloccato_senza_autorizzo(tmp_path: Path) -> None:
    res = _pre_tool(tmp_path, "write_file", {"Path": str(PROJECT_ROOT / "README.md")}, _wrap("sistema il README"))
    assert _decision(res) == "deny", res


# --- B. Soglia modello solo per subagent di verifica/audit -------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        {"TypeName": "browser", "Role": "Anteprima Documenti", "Prompt": "Apri http://127.0.0.1:8766/documenti e descrivi la pagina."},
        {"TypeName": "research", "Role": "Documentazione FastAPI", "Prompt": "Cerca come configurare StaticFiles in FastAPI."},
        {"TypeName": "image-generator", "Role": "Icona App", "Prompt": "Disegna un'icona per l'archivio documenti."},
    ],
)
def test_b_subagent_non_audit_non_bloccato_su_chat_medium(tmp_path: Path, args: dict) -> None:
    res = _pre_tool(tmp_path, "invoke_subagent", args, _wrap("procedi"), model="gemini-helium-medium")
    assert _decision(res) != "deny", res


def test_b_parola_sicurezza_in_ricerca_non_audit_non_chiede_xhigh(tmp_path: Path) -> None:
    args = {"TypeName": "research", "Role": "Normativa Cantieri", "Prompt": "Cerca le norme di sicurezza cantiere da citare nei DDT."}
    res = _pre_tool(tmp_path, "invoke_subagent", args, _wrap("procedi"), model="gemini-helium-high")
    assert _decision(res) != "deny", res


def test_b_audit_com21_su_chat_medium_resta_bloccato(tmp_path: Path) -> None:
    args = {"TypeName": "research", "Role": "Auditor COM-21", "Prompt": "Esegui il pre-controllo COM-21 (avvocato del diavolo) sul diff."}
    res = _pre_tool(tmp_path, "invoke_subagent", args, _wrap("procedi"), model="gemini-helium-medium")
    assert _decision(res) == "deny", res


def test_b_audit_sicurezza_su_chat_high_richiede_xhigh(tmp_path: Path) -> None:
    args = {"TypeName": "research", "Role": "Auditor Sicurezza", "Prompt": "Audit di sicurezza COM-21 sulla cifratura del Sync."}
    res = _pre_tool(tmp_path, "invoke_subagent", args, _wrap("procedi"), model="gemini-helium-high")
    assert _decision(res) == "deny", res


# --- C. Formato reale dei messaggi (SEGUE / STOP / AUTORIZZO) ----------------------------------------


@pytest.mark.parametrize("meta", [_META, _META_SETTINGS])
def test_c_segue_riconosciuto_nel_formato_reale(meta: str) -> None:
    res = _run("hook_pre_invocation.py", {"lastUserInput": _wrap("Parte 1 del piano\nSEGUE", meta), "invocationNum": 0})
    assert res.get("terminationBehavior") == "terminate", res
    assert "Ricevuto, attendo" in json.dumps(res, ensure_ascii=False), res


def test_c_stop_riconosciuto_nel_formato_reale() -> None:
    res = _run("hook_pre_invocation.py", {"lastUserInput": _wrap("STOP"), "invocationNum": 0})
    assert res.get("terminationBehavior") == "terminate", res


def test_c_segue_dentro_frase_non_vale_nel_formato_reale() -> None:
    res = _run("hook_pre_invocation.py", {"lastUserInput": _wrap("Poi SEGUE la parte due"), "invocationNum": 0})
    assert res.get("terminationBehavior", "") != "terminate", res


def test_c_autorizzo_in_messaggio_segue_non_vale_nel_formato_reale(tmp_path: Path) -> None:
    res = _pre_tool(tmp_path, "write_file", {"Path": str(PROJECT_ROOT / "README.md")}, _wrap("AUTORIZZO\nSEGUE"))
    assert _decision(res) == "deny", res


def test_c_autorizzo_valido_nel_formato_reale(tmp_path: Path) -> None:
    res = _pre_tool(tmp_path, "write_file", {"Path": str(PROJECT_ROOT / "README.md")}, _wrap("AUTORIZZO"))
    assert _decision(res) == "allow", res


# --- D. Comandi terminale --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cmd",
    [
        "del README.md",
        "cmd /c del /q README.md",
        "erase README.md",
        "rmdir /s /q backend",
        "rd /s /q backend",
        "ren README.md LEGGIMI.md",
        "move README.md docs\\README.md",
        "python -c \"open('x.txt','w').write('a')\"",
        "python dev/pulizia.py --write",
    ],
)
def test_d_scritture_terminale_senza_autorizzo_non_passano(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("vai avanti"))
    assert _decision(res) in ("deny", "ask", "force_ask"), (cmd, res)


@pytest.mark.parametrize(
    "cmd",
    [
        "git status --short",
        "git log --oneline -5",
        ".\\.venv\\Scripts\\python.exe -m pytest -q",
        ".\\.venv\\Scripts\\python.exe -m ruff check .",
        "python dev/check_ambiente.py --verifica",
        "Get-Content STATO_CORRENTE.md | Select-String -Pattern Passaggio",
    ],
)
def test_d_comandi_sola_lettura_restano_liberi(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("controlla"))
    assert _decision(res) == "allow", (cmd, res)
