"""Test di accettazione del revisore esterno - Blocco C1b (correzioni exit code e commit_guard).

Autore: RUOLO REVISORE (chat separata, Gemini Helium XHigh), 2027-01-01.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test errato
si ferma e chiede all'utente.

Problemi verificati sul disco durante la revisione C1 (2027-01-01):
  1. dev/check_ambiente.py (cmd_verify): con programmi indietro (outdated non vuoto), gov_ok=True e
     pre-commit mancante (commit_ok=False), restituisce exit 10 (semplice avviso) invece di 25 (blocco),
     sia senza interazione sia rispondendo 'n'.
  2. .agents/commit_guard.py: non blocca ancora le abbreviazioni di --no-verify (--no-v, --no-ver, ...),
     git config --rename-section core ..., powershell -EncodedCommand/-enc (fail-closed) e l'override di
     core.hooksPath tramite variabili d'ambiente Git (GIT_CONFIG_PARAMETERS, GIT_CONFIG_COUNT/KEY_0).

Criteri d'ufficio (scelta utente 1, 2027-01-01 19:32):
  C1b-1. Se il pre-commit manca, check_ambiente.py --verifica blocca sempre (exit 25, non 10), salvo
         priorita' al blocco governance (exit 15); se invece il pre-commit e' attivo, programmi indietro
         restano avviso (exit 10).
  C1b-2. Le chat AI non possono aggirare il pre-commit nemmeno con AUTORIZZO usando: abbreviazioni
         --no-v/--no-ver/--no-verif (commit e push), rename-section su 'core', powershell -EncodedCommand
         (fail-closed) o variabili d'ambiente GIT_CONFIG_PARAMETERS / GIT_CONFIG_COUNT+KEY_0.
  C1b-3. Nessun falso positivo sui comandi legittimi (es. --no-verify dentro il testo del messaggio di
         commit, -v/--verbose, rename-section su una sezione diversa da 'core').
"""

from __future__ import annotations

import builtins
import importlib.util
import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AGENTS_DIR = PROJECT_ROOT / ".agents"
CHECK_AMB = PROJECT_ROOT / "dev" / "check_ambiente.py"


def _load_check_ambiente():
    spec = importlib.util.spec_from_file_location("check_ambiente_c1b_acc", CHECK_AMB)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["check_ambiente_c1b_acc"] = mod
    spec.loader.exec_module(mod)
    return mod


def _prepara_manifest_con_outdated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mod) -> None:
    manifest = tmp_path / "ambiente_versioni.json"
    manifest.write_text(
        json.dumps(
            {
                "updated_by": "UFFICIO",
                "updated_at": "2027-01-01T10:00:00",
                "software": {
                    "inno_setup": {
                        "label": "Inno Setup 6",
                        "version": "6.7.3",
                        "winget_id": "JRSoftware.InnoSetup",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "MANIFEST_PATH", manifest)
    monkeypatch.setattr(
        mod,
        "collect_local_environment",
        lambda: {
            "python_version": "3.14.11",
            "requirements_lock_sha256": "",
            "dev_lock_sha256": "",
            "dev_tools": {},
            "software": {"inno_setup": {"version": ""}},
        },
    )


def _hook_mod():
    if str(AGENTS_DIR) not in sys.path:
        sys.path.insert(0, str(AGENTS_DIR))
    import hook_pre_tool_use  # noqa: PLC0415

    return hook_pre_tool_use


def _transcript(tmp_path: Path, first: str = "APRI SESSIONE") -> Path:
    path = tmp_path / "transcript.jsonl"
    events = [
        {"type": "USER_INPUT", "content": f"<USER_REQUEST>\n{first}\n</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "model": "gemini-4-helium-xhigh", "tool_calls": []},
    ]
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    return path


def _decisione(tmp_path: Path, cmd: str, last_input: str = "AUTORIZZO") -> str:
    mod = _hook_mod()
    res = mod.evaluate_pre_tool_use(
        {
            "transcriptPath": str(_transcript(tmp_path)),
            "lastUserInput": last_input,
            "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
        }
    )
    return str(res.get("decision"))


# ------------------------------------------------------------------------------------------------------------
# C1b-1. dev/check_ambiente.py: exit 25 (blocco) quando pre-commit manca anche se ci sono programmi indietro
# ------------------------------------------------------------------------------------------------------------


def test_check_ambiente_outdated_senza_pre_commit_blocca_non_interattivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_check_ambiente()
    _prepara_manifest_con_outdated(tmp_path, monkeypatch, mod)
    monkeypatch.setattr(mod, "_check_global_governance_detail", lambda: (True, "[OK] gov simulata", False))
    monkeypatch.setattr(mod, "verifica_controllo_commit", lambda _root=None: (False, "[DA RIALLINEARE] hook assente"))

    rc = mod.cmd_verify(interactive=False)
    assert rc == 25, f"Atteso exit 25 (blocco pre-commit), ottenuto {rc}"


def test_check_ambiente_outdated_senza_pre_commit_blocca_se_utente_rimanda(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_check_ambiente()
    _prepara_manifest_con_outdated(tmp_path, monkeypatch, mod)
    monkeypatch.setattr(mod, "_check_global_governance_detail", lambda: (True, "[OK] gov simulata", False))
    monkeypatch.setattr(mod, "verifica_controllo_commit", lambda _root=None: (False, "[DA RIALLINEARE] hook assente"))
    monkeypatch.setattr(builtins, "input", lambda _prompt="": "n")

    rc = mod.cmd_verify(interactive=True)
    assert rc == 25, f"Atteso exit 25 (blocco pre-commit) anche rispondendo 'n', ottenuto {rc}"


def test_check_ambiente_outdated_con_pre_commit_attivo_resta_avviso_10(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_check_ambiente()
    _prepara_manifest_con_outdated(tmp_path, monkeypatch, mod)
    monkeypatch.setattr(mod, "_check_global_governance_detail", lambda: (True, "[OK] gov simulata", False))
    monkeypatch.setattr(mod, "verifica_controllo_commit", lambda _root=None: (True, "[OK] hook attivo"))

    rc = mod.cmd_verify(interactive=False)
    assert rc == 10, f"Con pre-commit attivo i programmi indietro devono restare avviso (10), ottenuto {rc}"


def test_check_ambiente_priorita_governance_15_resta_invariata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_check_ambiente()
    _prepara_manifest_con_outdated(tmp_path, monkeypatch, mod)
    monkeypatch.setattr(mod, "_check_global_governance_detail", lambda: (False, "[BLOCCO] gov non allineata", False))
    monkeypatch.setattr(mod, "verifica_controllo_commit", lambda _root=None: (False, "[DA RIALLINEARE] hook assente"))

    rc = mod.cmd_verify(interactive=False)
    assert rc == 15, f"Con governance non allineata resta prioritario exit 15, ottenuto {rc}"


# ------------------------------------------------------------------------------------------------------------
# C1b-2. .agents/commit_guard.py: chiusura bypass residui anche con AUTORIZZO
# ------------------------------------------------------------------------------------------------------------

_BYPASS_AGGRAVATI = [
    "git commit --no-v -m prova",
    "git commit --no-ver -m prova",
    "git commit --no-verif -m prova",
    "git push --no-v origin feat/sync-cifrato",
    "git config --rename-section core oldcore",
    "git config rename-section core oldcore",
    "git config --local --rename-section core oldcore",
    "powershell -EncodedCommand Z2l0IGNvbW1pdCAtLW5vLXZlcmlmeQ==",
    "pwsh -enc Z2l0IGNvbW1pdCAtbiAtbSB4",
    "$env:GIT_CONFIG_PARAMETERS=\"'core.hooksPath=NUL'\"; git commit -m prova",
    "$env:GIT_CONFIG_COUNT=1; $env:GIT_CONFIG_KEY_0='core.hooksPath'; $env:GIT_CONFIG_VALUE_0='NUL'; git commit -m prova",
    "set GIT_CONFIG_PARAMETERS='core.hooksPath=NUL' && git commit -m prova",
]


@pytest.mark.parametrize("cmd", _BYPASS_AGGRAVATI)
def test_commit_guard_blocca_bypass_residui_anche_con_autorizzo(tmp_path: Path, cmd: str) -> None:
    assert _decisione(tmp_path, cmd, "AUTORIZZO") == "deny", f"Bypass non bloccato con AUTORIZZO: {cmd}"


# ------------------------------------------------------------------------------------------------------------
# C1b-3. Nessun falso positivo su comandi legittimi
# ------------------------------------------------------------------------------------------------------------

_LEGITTIMI_CON_AUTORIZZO = [
    'git commit -m "documenta --no-verify e --no-v"',
    "git commit -v -m prova",
    "git commit --verbose -m prova",
    "git config --rename-section branch.old branch.new",
]


@pytest.mark.parametrize("cmd", _LEGITTIMI_CON_AUTORIZZO)
def test_commit_guard_nessun_falso_positivo(tmp_path: Path, cmd: str) -> None:
    assert _decisione(tmp_path, cmd, "AUTORIZZO") == "allow", f"Falso positivo su comando legittimo: {cmd}"
