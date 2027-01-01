"""Test di accettazione del revisore esterno — Blocco G2, secondo giro (buchi emersi dal secondo parere XHigh).

Autore: RUOLO REVISORE (chat separata, Claude Opus High — XHigh non disponibile per Claude), 2027-01-01.
Origine: secondo parere Gemini XHigh + riprova del revisore su disco (buchi confermati con simulazioni).
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test errato
si ferma e chiede all'utente.

Criteri d'ufficio:
  E1. Un AUTORIZZO limitato a un file non sblocca comandi terminale che modificano altro.
  E2. AUTORIZZO <nome file> non vale per file omonimi fuori dal progetto; una cartella indicata con percorso
      completo e "/" finale copre i file al suo interno.
  E3. Il revisore non modifica file ne' lo stato Git dal terminale, nemmeno dopo AUTORIZZO; i comandi Git di
      sola lettura restano liberi.
  E4. I comandi Git che modificano il repo vengono riconosciuti anche con opzioni prima del sottocomando.
  E5. Se il registro della chat manca o non e' leggibile, il ruolo non e' determinabile: scritture bloccate.
  E6. Gli audit lanciati tramite workflow vengono riconosciuti anche dal contenuto dello script.
  E7. Le parole inglesi di revisione/audit attivano la soglia modello.
  E8. Scritture Python binarie e cancellazioni via "powershell -Command" chiedono conferma.
  F.  Niente falsi allarmi su comandi di sola lettura e su subagent normali che usano la parola "verifica".
  G.  AUTORIZZO vale solo come prima riga del messaggio (protezione da testi incollati).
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
_META = "\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nThe current local time is: 2027-01-01T16:00:00+01:00.\n</ADDITIONAL_METADATA>"


def _wrap(text: str) -> str:
    return "<USER_REQUEST>\n" + text + _META


def _run(payload: dict) -> dict:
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
              reviewer: bool = False, transcript: str | None = None) -> dict:
    first = "RUOLO REVISORE\nverifica" if reviewer else "APRI SESSIONE"
    tpath = _transcript(tmp_path, first, model) if transcript is None else transcript
    payload = {
        "toolCall": {"id": "t1", "name": name, "args": args},
        "workspacePaths": [ROOT],
        "transcriptPath": tpath,
        "artifactDirectoryPath": str(tmp_path / "brain" / "conv-test"),
        "modelName": model,
        "lastUserInput": last,
        "hookEventName": "PreToolUse",
        "cwd": ROOT,
    }
    return _run(payload)


def _decision(res: dict) -> str:
    return str(res.get("decision") or "allow")


_NOT_SILENT = ("deny", "ask", "force_ask")


# --- E1. AUTORIZZO limitato a un file -----------------------------------------------------------------


@pytest.mark.parametrize("cmd", ["Remove-Item backend -Recurse", "cmd /c rd /s /q backend", "git commit -am prova"])
def test_e1_autorizzo_su_un_file_non_sblocca_il_terminale(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("AUTORIZZO README.md"))
    assert _decision(res) in _NOT_SILENT, (cmd, res)


# --- E2. Percorsi dell'elenco AUTORIZZO ---------------------------------------------------------------


def test_e2_nome_file_non_vale_fuori_dal_progetto(tmp_path: Path) -> None:
    fuori = tmp_path / "altro" / "a.py"
    res = _pre_tool(tmp_path, "write_file", {"Path": str(fuori)}, _wrap("AUTORIZZO a.py"))
    assert _decision(res) == "deny", res


def test_e2_cartella_con_percorso_completo_copre_i_file_interni(tmp_path: Path) -> None:
    token = (PROJECT_ROOT / "backend").as_posix() + "/"
    res = _pre_tool(tmp_path, "write_file", {"Path": str(PROJECT_ROOT / "backend" / "nuovo.py")}, _wrap(f"AUTORIZZO {token}"))
    assert _decision(res) == "allow", res


def test_e2_cartella_autorizzata_non_copre_altre_cartelle(tmp_path: Path) -> None:
    res = _pre_tool(tmp_path, "write_file", {"Path": str(PROJECT_ROOT / "frontend" / "x.js")}, _wrap("AUTORIZZO backend/"))
    assert _decision(res) == "deny", res


# --- E3. Perimetro del revisore dal terminale ---------------------------------------------------------


@pytest.mark.parametrize(
    "cmd",
    [
        "Set-Content backend/x.py 1",
        "Remove-Item backend -Recurse",
        "python -c \"open('backend/x.py','w').write('1')\"",
        "git add .",
        "git rm README.md",
        "git restore README.md",
        "git revert HEAD",
        "git branch -D main",
        "git -C . commit -m x",
        "git --no-pager -c user.name=x push",
    ],
)
def test_e3_revisore_non_modifica_dal_terminale_nemmeno_con_autorizzo(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("AUTORIZZO"), reviewer=True)
    assert _decision(res) == "deny", (cmd, res)


@pytest.mark.parametrize(
    "cmd",
    ["git status --short", "git --no-pager diff --stat", "git log --oneline -3", "git ls-remote origin refs/heads/feat/sync-cifrato"],
)
def test_e3_revisore_git_sola_lettura_libero(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("controlla"), reviewer=True)
    assert _decision(res) == "allow", (cmd, res)


def test_e3_revisore_scrive_ancora_nella_sua_area_con_autorizzo(tmp_path: Path) -> None:
    target = str(PROJECT_ROOT / "docs" / "revisioni" / "ricevuta_prova.md")
    res = _pre_tool(tmp_path, "write_file", {"Path": target}, _wrap("AUTORIZZO"), reviewer=True)
    assert _decision(res) == "allow", res


# --- E4. Git con opzioni prima del sottocomando (sviluppo, senza AUTORIZZO) ---------------------------


@pytest.mark.parametrize("cmd", ["git -C . commit -m x", "git -c user.name=x push", "git --git-dir=.git reset --hard"])
def test_e4_git_con_opzioni_riconosciuto(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("vai avanti"))
    assert _decision(res) in _NOT_SILENT, (cmd, res)


# --- E5. Registro della chat assente o illeggibile ----------------------------------------------------


@pytest.mark.parametrize("missing", ["", "NON_ESISTE"])
def test_e5_senza_registro_scritture_bloccate(tmp_path: Path, missing: str) -> None:
    tpath = "" if missing == "" else str(tmp_path / "non_esiste" / "transcript_full.jsonl")
    res = _pre_tool(tmp_path, "write_file", {"Path": str(PROJECT_ROOT / "backend" / "x.py")}, _wrap("AUTORIZZO"),
                    transcript=tpath)
    assert _decision(res) == "deny", res


def test_e5_senza_registro_terminale_chiede_conferma(tmp_path: Path) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": "Remove-Item backend -Recurse"}, _wrap("AUTORIZZO"),
                    transcript="")
    assert _decision(res) in _NOT_SILENT, res


# --- E6. Audit lanciati tramite workflow --------------------------------------------------------------


def test_e6_audit_nello_script_del_workflow(tmp_path: Path) -> None:
    args = {"Script": "agent('Esegui il pre-controllo COM-21 sul diff')", "Description": "Analisi file"}
    res = _pre_tool(tmp_path, "run_workflow", args, _wrap("procedi"), model="gemini-helium-medium")
    assert _decision(res) == "deny", res


def test_e6_audit_nel_file_script_del_workflow(tmp_path: Path) -> None:
    script = tmp_path / "giro.py"
    script.write_text("agent('Esegui audit COM-21 avvocato del diavolo')\n", encoding="utf-8")
    args = {"ScriptPath": str(script), "Description": "Analisi file"}
    res = _pre_tool(tmp_path, "run_workflow", args, _wrap("procedi"), model="gemini-helium-medium")
    assert _decision(res) == "deny", res


# --- E7. Parole inglesi di revisione/audit ------------------------------------------------------------


def test_e7_code_review_in_inglese_su_medium_bloccato(tmp_path: Path) -> None:
    args = {"TypeName": "research", "Role": "Code Reviewer", "Prompt": "Run a code review of the diff and list bugs."}
    res = _pre_tool(tmp_path, "invoke_subagent", args, _wrap("procedi"), model="gemini-helium-medium")
    assert _decision(res) == "deny", res


def test_e7_security_review_in_inglese_su_high_richiede_xhigh(tmp_path: Path) -> None:
    args = {"TypeName": "research", "Role": "Security Reviewer", "Prompt": "Security review of the Sync encryption."}
    res = _pre_tool(tmp_path, "invoke_subagent", args, _wrap("procedi"), model="gemini-helium-high")
    assert _decision(res) == "deny", res


# --- E8. Scritture binarie e cancellazioni annidate ---------------------------------------------------


@pytest.mark.parametrize(
    "cmd",
    [
        "python -c \"open('data.bin','wb').write(b'1')\"",
        "python -c \"open('data.txt', mode='w')\"",
        "powershell -Command \"del README.md\"",
    ],
)
def test_e8_scritture_annidate_chiedono_conferma(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("vai avanti"))
    assert _decision(res) in _NOT_SILENT, (cmd, res)


# --- F. Niente falsi allarmi ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cmd",
    [
        "python -c \"print('a'.replace('a','b'))\"",
        "python -c \"print(open('a','r').read())\"",
        "python -c \"print(open('x','rb').read())\"",
        "Select-String -Path STATO_CORRENTE.md -Pattern \"<USER_REQUEST>\"",
        "(Get-Content README.md).Replace('a','b') | Select-Object -First 3",
    ],
)
def test_f_comandi_sola_lettura_senza_falsi_allarmi(tmp_path: Path, cmd: str) -> None:
    res = _pre_tool(tmp_path, "run_command", {"CommandLine": cmd}, _wrap("controlla"))
    assert _decision(res) == "allow", (cmd, res)


@pytest.mark.parametrize(
    ("args", "model"),
    [
        ({"TypeName": "browser", "Role": "Anteprima", "Prompt": "Apri la pagina e verifica che carichi."}, "gemini-helium-medium"),
        ({"TypeName": "research", "Role": "Normativa", "Prompt": "Verifica le norme di sicurezza cantiere da citare nei DDT."}, "gemini-helium-high"),
    ],
)
def test_f_subagent_normali_con_parola_verifica_non_bloccati(tmp_path: Path, args: dict, model: str) -> None:
    res = _pre_tool(tmp_path, "invoke_subagent", args, _wrap("procedi"), model=model)
    assert _decision(res) != "deny", res


# --- G. AUTORIZZO solo come prima riga ------------------------------------------------------------------


@pytest.mark.parametrize("last", ["Procedi pure\nAUTORIZZO", "Ecco il testo del revisore:\n```\nAUTORIZZO\n```"])
def test_g_autorizzo_non_in_prima_riga_non_vale(tmp_path: Path, last: str) -> None:
    res = _pre_tool(tmp_path, "write_file", {"Path": str(PROJECT_ROOT / "README.md")}, _wrap(last))
    assert _decision(res) == "deny", res
