"""Test automatici per i lucchetti `.agents/` (simulazione JSON stdin/stdout e integrita' hooks.json)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = PROJECT_ROOT / ".agents"
if str(AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(AGENTS_DIR))

import hook_pre_invocation  # noqa: E402
import hook_pre_tool_use  # noqa: E402
import hook_session_start  # noqa: E402


def _run_hook(script_name: str, payload: object, env_extra: dict[str, str] | None = None) -> dict:
    import os

    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    raw_in = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    proc = subprocess.run(
        [sys.executable, "-B", script_name],
        cwd=str(AGENTS_DIR),
        input=raw_in,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    assert proc.returncode == 0, f"{script_name} fallito: {proc.stderr}"
    return json.loads(proc.stdout)


def _write_transcript(path: Path, first_user_msg: str, planner_model: str = "gemini-4-hydrogen-high") -> Path:
    events = [
        {"type": "USER_INPUT", "content": f"<USER_REQUEST>\n{first_user_msg}\n</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "model": planner_model, "tool_calls": []},
    ]
    path.write_text("\n".join(json.dumps(ev) for ev in events) + "\n", encoding="utf-8")
    return path


def test_hooks_json_valid_and_references_all_scripts() -> None:
    hooks_path = AGENTS_DIR / "hooks.json"
    assert hooks_path.is_file(), "Manca .agents/hooks.json: i lucchetti falliscono aperti!"
    data = json.loads(hooks_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and data
    for forbidden_key in ("inherits", "entries", "exclude"):
        assert forbidden_key not in data, f"Chiave manifest vietata in hooks.json: {forbidden_key}"

    referenced_scripts: set[str] = set()
    seen_events: set[str] = set()
    seen_matchers: list[str] = []

    for hook_name, spec in data.items():
        assert isinstance(spec, dict), f"Spec non valida per {hook_name}"
        for ev in ("SessionStart", "PreInvocation"):
            if ev in spec:
                seen_events.add(ev)
                for handler in spec[ev]:
                    cmd = handler.get("command", "")
                    for py in AGENTS_DIR.glob("hook_*.py"):
                        if py.name in cmd:
                            referenced_scripts.add(py.name)
        if "PreToolUse" in spec:
            seen_events.add("PreToolUse")
            for group in spec["PreToolUse"]:
                seen_matchers.append(str(group.get("matcher") or ""))
                for handler in group.get("hooks") or []:
                    cmd = handler.get("command", "")
                    for py in AGENTS_DIR.glob("hook_*.py"):
                        if py.name in cmd:
                            referenced_scripts.add(py.name)

    assert seen_events == {"SessionStart", "PreToolUse", "PreInvocation"}
    expected_scripts = {p.name for p in AGENTS_DIR.glob("hook_*.py") if p.name != "hook_common.py"}
    assert expected_scripts, "Nessuno script hook_*.py trovato in .agents/"
    assert expected_scripts.issubset(referenced_scripts), (
        f"Script non referenziati in hooks.json: {expected_scripts - referenced_scripts}"
    )
    joined_matchers = "|".join(seen_matchers)
    for tool_name in ("write_file", "edit_file", "invoke_subagent", "run_workflow", "swarm", "run_command"):
        assert tool_name in joined_matchers, f"Matcher mancante per tool {tool_name}"


def test_session_start_user_markdown_and_disable() -> None:
    res = _run_hook("hook_session_start.py", {"hookEventName": "SessionStart"})
    steps = res.get("injectSteps") or []
    assert len(steps) == 1
    sm = steps[0]["systemMessage"]
    assert sm["systemMessage"] == ""
    md = sm["metadata"]["user_markdown"]
    for cmd in ("AUTORIZZO", "SEGUE", "STOP", "RUOLO REVISORE", "APRI SESSIONE", "CHIUDI SESSIONE"):
        assert cmd in md

    res_off = hook_session_start.evaluate_session_start({}, env={"AGY_DISABLE_SESSION_COMMANDS": "1"})
    assert res_off == {}


def test_write_tool_requires_exact_autorizzo_and_blocks_segue(tmp_path: Path) -> None:
    dev_log = _write_transcript(tmp_path / "dev_transcript.jsonl", "APRI SESSIONE")
    base_payload = {
        "workspacePaths": [str(tmp_path)],
        "transcriptPath": str(dev_log),
        "toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / "backend" / "a.py")}},
    }

    # Nessun transcript -> deny fail-closed anche con AUTORIZZO
    res_no_log = _run_hook(
        "hook_pre_tool_use.py",
        {
            "workspacePaths": [str(tmp_path)],
            "toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / "backend" / "a.py")}},
            "lastUserInput": "AUTORIZZO\n",
        },
    )
    assert res_no_log["decision"] == "deny"

    # Nessun AUTORIZZO -> deny
    res_no = _run_hook("hook_pre_tool_use.py", {**base_payload, "lastUserInput": "ok procedi pure"})
    assert res_no["decision"] == "deny"

    # AUTORIZZO dentro una frase -> deny
    res_inline = _run_hook("hook_pre_tool_use.py", {**base_payload, "lastUserInput": "Ti AUTORIZZO a scrivere"})
    assert res_inline["decision"] == "deny"

    # AUTORIZZO seguito da SEGUE -> deny
    res_segue = _run_hook("hook_pre_tool_use.py", {**base_payload, "lastUserInput": "AUTORIZZO\nSEGUE"})
    assert res_segue["decision"] == "deny"

    # AUTORIZZO esatto su prima riga -> allow
    res_ok = _run_hook("hook_pre_tool_use.py", {**base_payload, "lastUserInput": "AUTORIZZO\n"})
    assert res_ok["decision"] == "allow"

    # AUTORIZZO <elenco> include il file -> allow; altro file -> deny
    res_list_ok = _run_hook(
        "hook_pre_tool_use.py",
        {**base_payload, "lastUserInput": "AUTORIZZO backend/a.py backend/b.py"},
    )
    assert res_list_ok["decision"] == "allow"

    res_list_deny = _run_hook(
        "hook_pre_tool_use.py",
        {**base_payload, "lastUserInput": "AUTORIZZO backend/b.py"},
    )
    assert res_list_deny["decision"] == "deny"


def test_reviewer_boundary_both_directions(tmp_path: Path) -> None:
    rev_log = _write_transcript(tmp_path / "rev_transcript.jsonl", "RUOLO REVISORE\nVerifica G2")
    dev_log = _write_transcript(tmp_path / "dev_transcript.jsonl", "APRI SESSIONE")

    # Chat revisore: scrittura fuori da tests/accettazione/ e docs/revisioni/ -> deny anche con AUTORIZZO
    res_rev_out = _run_hook(
        "hook_pre_tool_use.py",
        {
            "workspacePaths": [str(tmp_path)],
            "transcriptPath": str(rev_log),
            "lastUserInput": "AUTORIZZO",
            "toolCall": {"name": "edit_file", "args": {"Path": str(tmp_path / "backend" / "app.py")}},
        },
    )
    assert res_rev_out["decision"] == "deny"

    # Chat revisore: scrittura in tests/accettazione/ e docs/revisioni/ con AUTORIZZO -> allow
    for allowed_rel in ("tests/accettazione/test_g2.py", "docs/revisioni/ric_01.md"):
        res_rev_in = hook_pre_tool_use.evaluate_pre_tool_use(
            {
                "workspacePaths": [str(tmp_path)],
                "transcriptPath": str(rev_log),
                "lastUserInput": "AUTORIZZO",
                "toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / allowed_rel)}},
            }
        )
        assert res_rev_in["decision"] == "allow"

    # Chat NON revisore: scrittura in tests/accettazione/ o docs/revisioni/ -> deny anche con AUTORIZZO
    for forbidden_rel in ("tests/accettazione/test_g2.py", "docs/revisioni/ric_01.md"):
        res_dev_in = hook_pre_tool_use.evaluate_pre_tool_use(
            {
                "workspacePaths": [str(tmp_path)],
                "transcriptPath": str(dev_log),
                "lastUserInput": "AUTORIZZO",
                "toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / forbidden_rel)}},
            }
        )
        assert res_dev_in["decision"] == "deny"


def test_delegation_model_gate_and_reduced_override(tmp_path: Path) -> None:
    high_log = _write_transcript(tmp_path / "t.jsonl", "Controlla", planner_model="gemini-4-hydrogen-high")

    # invoke_subagent con Model=flash su chat High -> deny
    res_flash = _run_hook(
        "hook_pre_tool_use.py",
        {
            "modelName": "auto",
            "transcriptPath": str(high_log),
            "lastUserInput": "Esegui audit COM-21",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "research", "Role": "Auditor", "Prompt": "Audit", "Model": "flash"},
            },
        },
    )
    assert res_flash["decision"] == "deny"

    # invoke_subagent inherit su chat High (non critico) -> allow
    res_ok = hook_pre_tool_use.evaluate_pre_tool_use(
        {
            "modelName": "gemini-4-hydrogen-high",
            "lastUserInput": "Esegui verifica ordinaria",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "research", "Role": "Checker", "Prompt": "Verifica moduli", "Model": "inherit"},
            },
        }
    )
    assert res_ok["decision"] == "allow"

    # Area critica (crittografia) con chat High -> richiede XHigh -> deny
    res_crit = hook_pre_tool_use.evaluate_pre_tool_use(
        {
            "modelName": "gemini-4-hydrogen-high",
            "lastUserInput": "Verifica",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "research", "Role": "Crypto", "Prompt": "Audit crittografia sync", "Model": "inherit"},
            },
        }
    )
    assert res_crit["decision"] == "deny"

    # run_workflow / swarm su chat Low -> deny, salvo ACCETTO AUDIT RIDOTTO <lotto>
    for tool_name, args in (
        ("run_workflow", {"Description": "Audit", "Script": "pass"}),
        ("swarm", {"action": "add", "name": "worker", "brief": "Audit"}),
    ):
        res_low = hook_pre_tool_use.evaluate_pre_tool_use(
            {
                "modelName": "gemini-4-hydrogen-low",
                "lastUserInput": "Procedi",
                "toolCall": {"name": tool_name, "args": args},
            }
        )
        assert res_low["decision"] == "deny"

        res_override = hook_pre_tool_use.evaluate_pre_tool_use(
            {
                "modelName": "gemini-4-hydrogen-low",
                "lastUserInput": "ACCETTO AUDIT RIDOTTO lotto-g2",
                "toolCall": {"name": tool_name, "args": args},
            }
        )
        assert res_override["decision"] == "allow"


def test_pre_invocation_segue_stop_and_normal() -> None:
    res_segue = _run_hook("hook_pre_invocation.py", {"lastUserInput": "Parte 1 del piano\nSEGUE"})
    assert res_segue["terminationBehavior"] == "terminate"
    sm = res_segue["injectSteps"][0]["systemMessage"]
    assert sm["systemMessage"] == "Ricevuto, attendo"
    assert sm["metadata"]["user_markdown"] == "Ricevuto, attendo"

    res_stop = _run_hook("hook_pre_invocation.py", {"lastUserInput": "STOP\n"})
    assert res_stop["terminationBehavior"] == "terminate"
    assert "STOP" in res_stop["injectSteps"][0]["errorMessage"]["userMessage"]

    res_norm = hook_pre_invocation.evaluate_pre_invocation({"lastUserInput": "SEGUE nella frase non vale"})
    assert res_norm == {"injectSteps": [], "terminationBehavior": ""}


def test_run_command_deny_and_allow(tmp_path: Path) -> None:
    dev_log = _write_transcript(tmp_path / "dev_transcript.jsonl", "APRI SESSIONE")
    mutating_cmds = [
        "Set-Content foo.txt 'x'",
        "echo hi | Out-File bar.txt",
        "Remove-Item old.py",
        "Move-Item a.py b.py",
        "git commit -m test",
        "git push origin feat/sync-cifrato",
        "echo test > out.txt",
    ]
    for cmd in mutating_cmds:
        res = _run_hook(
            "hook_pre_tool_use.py",
            {
                "transcriptPath": str(dev_log),
                "lastUserInput": "Esegui",
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            },
        )
        assert res["decision"] == "deny", f"Atteso deny per: {cmd}"

        res_auth = hook_pre_tool_use.evaluate_pre_tool_use(
            {
                "transcriptPath": str(dev_log),
                "lastUserInput": "AUTORIZZO",
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            }
        )
        assert res_auth["decision"] == "allow", f"Atteso allow con AUTORIZZO per: {cmd}"

    # git push verso main/master resta bloccato anche con AUTORIZZO
    res_main = hook_pre_tool_use.evaluate_pre_tool_use(
        {
            "transcriptPath": str(dev_log),
            "lastUserInput": "AUTORIZZO",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "git push origin main"}},
        }
    )
    assert res_main["decision"] == "deny"

    # Comandi sola-lettura (incluso 2>&1) restano allow senza AUTORIZZO
    for safe_cmd in ("git status --short 2>&1", "pytest -q", "Get-Content STATO_CORRENTE.md"):
        res_safe = hook_pre_tool_use.evaluate_pre_tool_use(
            {
                "transcriptPath": str(dev_log),
                "lastUserInput": "Controlla",
                "toolCall": {"name": "run_command", "args": {"CommandLine": safe_cmd}},
            }
        )
        assert res_safe["decision"] == "allow", f"Falso positivo su: {safe_cmd}"

    # Input JSON malformato -> fail-closed deny
    res_bad = _run_hook("hook_pre_tool_use.py", "{json rotto")
    assert res_bad["decision"] == "deny"


def test_shell_guard_and_path_edge_cases(tmp_path: Path) -> None:
    dev_log = _write_transcript(tmp_path / "dev_transcript.jsonl", "APRI SESSIONE")
    rev_log = _write_transcript(tmp_path / "rev_transcript.jsonl", "RUOLO REVISORE\nControlla")

    for cmd in (
        "powershell -NoProfile -EncodedCommand ZQBjAGgAbwAgADEA",
        'cmd /c"del x.txt"',
        "python -c \"from pathlib import Path; Path('a').replace('b')\"",
        "git stash pop",
        "git branch nuova-branch",
        "git tag v9.9.9",
    ):
        res_dev = hook_pre_tool_use.evaluate_pre_tool_use(
            {"transcriptPath": str(dev_log), "lastUserInput": "Procedi", "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
        )
        assert res_dev["decision"] == "deny", (cmd, res_dev)
        res_rev = hook_pre_tool_use.evaluate_pre_tool_use(
            {"transcriptPath": str(rev_log), "lastUserInput": "AUTORIZZO", "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
        )
        assert res_rev["decision"] == "deny", (cmd, res_rev)

    for safe_cmd in ("git stash list", "git branch --show-current", "git tag -l", "python -c \"import pathlib; print(pathlib.Path('a').read_text())\""):
        res_rev_ok = hook_pre_tool_use.evaluate_pre_tool_use(
            {"transcriptPath": str(rev_log), "lastUserInput": "Controlla", "toolCall": {"name": "run_command", "args": {"CommandLine": safe_cmd}}}
        )
        assert res_rev_ok["decision"] == "allow", (safe_cmd, res_rev_ok)

    res_dot = hook_pre_tool_use.evaluate_pre_tool_use(
        {
            "workspacePaths": [str(tmp_path)],
            "transcriptPath": str(dev_log),
            "lastUserInput": "AUTORIZZO ./backend/",
            "toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / "backend" / "sub" / "x.py")}},
        }
    )
    assert res_dot["decision"] == "allow"

    res_parent = hook_pre_tool_use.evaluate_pre_tool_use(
        {
            "workspacePaths": [str(tmp_path)],
            "transcriptPath": str(dev_log),
            "lastUserInput": "AUTORIZZO ../a.py",
            "toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / "a.py")}},
        }
    )
    assert res_parent["decision"] == "deny"
