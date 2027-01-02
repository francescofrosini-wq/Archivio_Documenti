"""Test di accettazione integrativi del revisore esterno — 5 rilievi su verifica_ricevuta e commit_guard.

Autore: RUOLO REVISORE (chat separata, Gemini Helium XHigh), 2027-01-02.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli (e senza modificare
tests/accettazione/test_accettazione_ruolo_e_ricevute.py, impronta FB52CAA202D23F70).

Rilievi coperti:
  F1. Bypass rinomina (code 'R') in dev/verifica_ricevuta.py: rinominare un'area critica o
      tests/file_size_baseline.json (anche se non coperti da ricevuta attiva) deve essere bloccato.
  F2. Sospensione indebita: una ricevuta ROSSO o SOSPESA con 'Sostituisce:' non deve disattivare una
      ricevuta VERDE attiva.
  F3. _parse_esito_status deve ignorare testo barrato ~~...~~ e rifiutare 'non verde'; git rm di una
      ricevuta in docs/revisioni/ deve essere bloccato da --staged.
  F4. Default --root da sottocartella (non Path.cwd()) e unione HEAD + staged di dev/aree_critiche.json.
  F5. Bordi residui di git push su main/master in .agents/commit_guard.py: -C<dir> attaccato,
      cd/Set-Location <dir>; git push, 'git push origin :', -c push.default=matching, e fail-closed su
      'git push' nudo con repo_dir=None o HEAD detached.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AGENTS_DIR = PROJECT_ROOT / ".agents"
VERIFICA_RIC = PROJECT_ROOT / "dev" / "verifica_ricevuta.py"
AREE_CRITICHE = PROJECT_ROOT / "dev" / "aree_critiche.json"
GIT = shutil.which("git")
_GIT_ID = ["-c", "user.name=Revisore", "-c", "user.email=revisore@example.invalid", "-c", "commit.gpgsign=false"]


def _sha16_lf(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([GIT, *_GIT_ID, *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def _repo(tmp_path: Path, name: str = "repo", branch: str = "feat/prova") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    assert _git(repo, "init", "-q").returncode == 0
    assert _git(repo, "checkout", "-q", "-b", branch).returncode == 0
    return repo


def _commit_all(repo: Path, msg: str = "base") -> None:
    assert _git(repo, "add", "-A").returncode == 0
    res = _git(repo, "commit", "-q", "-m", msg)
    assert res.returncode == 0, res.stdout + res.stderr


def _run_verifica(repo: Path, *args: str, script: Path | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess:
    exe_script = script or VERIFICA_RIC
    assert exe_script.is_file(), "Manca dev/verifica_ricevuta.py"
    return subprocess.run([sys.executable, str(exe_script), *args], cwd=str(cwd or repo), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def _receipt_md(title: str, hashes: list[tuple[str, str]], esito: str = "🟢 **VERDE**", extra: list[str] | None = None) -> str:
    head = [f"# Ricevuta di Revisione — {title}", "", f"- **Esito:** {esito}", *(extra or [])]
    body = "\n".join(f"{h}  {p}" for h, p in hashes)
    return "\n".join(head + ["", "## Impronte", "```text", body, "```", ""])


def _decisione_push(tmp_path: Path, cmd: str, repo: Path | None = None, last_input: str = "AUTORIZZO") -> str:
    if str(AGENTS_DIR) not in sys.path:
        sys.path.insert(0, str(AGENTS_DIR))
    import hook_pre_tool_use  # noqa: PLC0415

    tlog = tmp_path / "transcript.jsonl"
    events = [
        {"type": "USER_INPUT", "content": "<USER_REQUEST>\nAPRI SESSIONE\n</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "model": "gemini-4-helium-xhigh", "tool_calls": []},
    ]
    tlog.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    payload: dict[str, object] = {
        "transcriptPath": str(tlog),
        "lastUserInput": last_input,
        "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
    }
    if repo is not None:
        payload["workspacePaths"] = [str(repo)]
        payload["cwd"] = str(repo)
    return str(hook_pre_tool_use.evaluate_pre_tool_use(payload).get("decision"))


# F1. Bypass rinomina su aree critiche e baseline (anche non coperte da ricevuta attiva)
@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize(("src", "dst"), [
    ("tests/test_file_size_ratchet.py", "tests/old_ratchet.py"),
    ("tests/file_size_baseline.json", "tests/bak.json"),
    ("dev/aree_critiche.json", "dev/old_aree.json"),
    ("backend/storage/secrets_dpapi.py", "app/x.py"),
])
def test_f1_rinomina_area_critica_o_baseline_bloccata(tmp_path: Path, src: str, dst: str) -> None:
    repo = _repo(tmp_path)
    _write(repo / "dev/aree_critiche.json", AREE_CRITICHE.read_text(encoding="utf-8"))
    if src != "dev/aree_critiche.json":
        _write(repo / src, "contenuto = 1\n")
    (repo / dst).parent.mkdir(parents=True, exist_ok=True)
    _commit_all(repo)
    assert _git(repo, "mv", src, dst).returncode == 0
    res = _run_verifica(repo, "--root", str(repo), "--staged")
    assert res.returncode != 0, f"Bypass rinomina {src} -> {dst}: {res.stdout}{res.stderr}"


# F2. Una ricevuta ROSSO o SOSPESA con 'Sostituisce:' non puo' revocare una VERDE attiva
@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize("bad_esito", ["🔴 **ROSSO**", "**SOSPESA**"])
def test_f2_ricevuta_non_verde_non_sospende_ricevuta_attiva(tmp_path: Path, bad_esito: str) -> None:
    repo = _repo(tmp_path)
    _write(repo / "app/a.py", "v = 1\n")
    _write(repo / "docs/revisioni/ricevuta_ok.md", _receipt_md("OK", [(_sha16_lf("v = 1\n"), "app/a.py")]))
    _commit_all(repo)
    _write(repo / "app/a.py", "v = 2\n")
    _write(
        repo / "docs/revisioni/ricevuta_bad.md",
        _receipt_md("BAD", [(_sha16_lf("v = 2\n"), "app/a.py")], esito=bad_esito, extra=["- **Sostituisce:** `ricevuta_ok.md`"]),
    )
    assert _git(repo, "add", "-A").returncode == 0
    res = _run_verifica(repo, "--root", str(repo), "--staged")
    assert res.returncode != 0, f"Ricevuta {bad_esito} ha disattivato ricevuta_ok.md: {res.stdout}{res.stderr}"


# F3. Testo barrato ~~VERDE~~, 'non verde' e cancellazione ricevute in docs/revisioni/
@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize("esito", ["~~🟢 **VERDE**~~ → **ROSSO**", "non verde"])
def test_f3_esito_barrato_o_negato_non_autorizza_area_critica(tmp_path: Path, esito: str) -> None:
    repo = _repo(tmp_path)
    txt = "# hook\n"
    _write(repo / ".agents/guard.py", txt)
    _write(repo / "docs/revisioni/ricevuta_x.md", _receipt_md("X", [(_sha16_lf(txt), ".agents/guard.py")], esito=esito))
    assert _git(repo, "add", "-A").returncode == 0
    res = _run_verifica(repo, "--root", str(repo), "--staged")
    assert res.returncode != 0, f"Esito '{esito}' classificato erroneamente VERDE: {res.stdout}{res.stderr}"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_f3_cancellazione_ricevuta_bloccata(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(repo / "docs/revisioni/ricevuta_a.md", _receipt_md("A", []))
    _commit_all(repo)
    assert _git(repo, "rm", "-q", "docs/revisioni/ricevuta_a.md").returncode == 0
    res = _run_verifica(repo, "--root", str(repo), "--staged")
    assert res.returncode != 0, "Cancellazione di una ricevuta in docs/revisioni/ non bloccata"


# F4. Default --root da sottocartella e unione HEAD + staged di dev/aree_critiche.json
@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_f4_default_root_da_sottocartella(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    copied = repo / "dev/verifica_ricevuta.py"
    _write(copied, VERIFICA_RIC.read_text(encoding="utf-8"))
    sub = repo / "sottocartella"
    sub.mkdir()
    _commit_all(repo)
    _write(repo / ".agents/nuovo.py", "x = 1\n")
    assert _git(repo, "add", ".agents/nuovo.py").returncode == 0
    res = _run_verifica(repo, "--staged", script=copied, cwd=sub)
    assert res.returncode != 0, f"Da sottocartella senza --root non ha bloccato .agents/nuovo.py: {res.stdout}{res.stderr}"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_f4_aree_critiche_usa_unione_head_e_staged(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(repo / "dev/aree_critiche.json", AREE_CRITICHE.read_text(encoding="utf-8"))
    _write(repo / "backend/storage/secrets_dpapi.py", "k = 1\n")
    _commit_all(repo)
    svuotato = json.dumps({"prefixes": [], "patterns": [], "files": []}, indent=2) + "\n"
    _write(repo / "dev/aree_critiche.json", svuotato)
    _write(repo / "docs/revisioni/ricevuta_cfg.md", _receipt_md("CFG", [(_sha16_lf(svuotato), "dev/aree_critiche.json")]))
    _write(repo / "backend/storage/secrets_dpapi.py", "k = 2\n")
    assert _git(repo, "add", "-A").returncode == 0
    res = _run_verifica(repo, "--root", str(repo), "--staged")
    assert res.returncode != 0, "Rimozione da aree_critiche.json ha scoperto secrets_dpapi.py nello stesso commit"


# F5. Bordi residui di git push in .agents/commit_guard.py
@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_f5_push_bordi_residui_bloccati_e_feat_liberi(tmp_path: Path) -> None:
    repo_main = _repo(tmp_path, name="r_main", branch="main")
    repo_det = _repo(tmp_path, name="r_det", branch="feat/altro")
    _write(repo_det / "a.txt", "1\n")
    _commit_all(repo_det)
    assert _git(repo_det, "checkout", "-q", "--detach", "HEAD").returncode == 0
    repo_ok = _repo(tmp_path, name="r_ok", branch="feat/ok")

    bloccati = [
        (f'git -C"{repo_main}" push', repo_ok),
        (f'Set-Location "{repo_main}"; git push', repo_ok),
        (f'cd "{repo_main}"; git push', repo_ok),
        ("git push origin :", repo_ok),
        ("git -c push.default=matching push origin", repo_ok),
        ("git push", None),
        ("git push", repo_det),
    ]
    for cmd, ctx_repo in bloccati:
        assert _decisione_push(tmp_path, cmd, repo=ctx_repo) == "deny", f"Bypass non bloccato: {cmd} (repo={ctx_repo})"

    assert _decisione_push(tmp_path, f'Set-Location "{repo_ok}"; git push', repo=repo_main) == "allow"
    assert _decisione_push(tmp_path, "git push origin feat/sync-cifrato", repo=None) == "allow"
