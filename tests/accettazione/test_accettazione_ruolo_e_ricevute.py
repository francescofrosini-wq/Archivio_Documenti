"""Test di accettazione del revisore esterno — Ruolo, Garanzia Offline, Ricevute (DEV-18) e DEV-17.

Autore: RUOLO REVISORE (chat separata, Gemini Helium XHigh), 2027-01-02.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test
errato si ferma e chiede all'utente.

Criteri d'ufficio concordati con le 6 correzioni della revisione (2027-01-02):
  CR-1. docs/governance/carta_del_ruolo.md (<=120 righe) separa Titolare / Sviluppatore / Revisore Esterno
        (permessi, divieti, fermate obbligatorie, divieto di auto-certificazione, limiti noti degli hook).
        GLOBAL_GEMINI.md la richiama restando <= 50 righe.
  CR-2. Garanzia lavoro offline documentata in docs/governance/ (nessun controllo di rete come pip-audit o
        CI GitHub puo' bloccare git commit locali su feat/...); zero import di rete / pip-audit in
        dev/controllo_commit.py e dev/verifica_ricevuta.py.
  CR-3. dev/verifica_ricevuta.py (sola lettura, offline, exit 0/1) supporta:
        - --staged [--root <path>]: verifica i blob in commit (git show :<file>, LF, SHA-256 16 hex
          case-insensitive), incluse cancellazioni e rinomine; distingue ATTIVE vs SOSPESA (anche se
          sostituite via 'Sostituisce:', ignorando 'SOSPESA' citato tra parentesi, accettando 'Esito
          complessivo:'/'Esito revisore:', sospensione via 'Sostituisce:', rifiuto di esiti misti con
          ROSSO (incluso 'ROSSO (commercializzazione)', regola unica Kit_Postazione 564a9e5) e sezioni
          '# <repo>' / '# C:\\...\\<altro>').
        - --tutti [--root <path>]: elenca in output i file tracciati mai coperti da ricevuta attiva e
          restituisce exit != 0 se una ricevuta attiva ha impronte divergenti.
        - Aree critiche comuni: .agents/, .githooks/, docs/governance/, tests/accettazione/,
          tests/test_file_size_ratchet.py, dev/controllo_commit.py, dev/controllo_segreti.py,
          dev/verifica_ricevuta.py, dev/aree_critiche.json.
        - Aree critiche specifiche di Archivio_Documenti dichiarate in dev/aree_critiche.json (non cablate
          in verifica_ricevuta.py per riuso in Kit_Postazione): backend/storage/sync/,
          backend/storage/sync_manager.py, backend/api/sync_*, backend/storage/migrations/,
          backend/storage/secrets_dpapi.py, backend/api/security.py.
  CR-4. DEV-17 (tests/file_size_baseline.json vs HEAD): sole riduzioni o rimozioni in 'files' sono
        libere; modifiche a excluded_files, excluded_dirs, default_limit, tests_limit, rialzi/aggiunte
        in 'files' o JSON corrotto richiedono ricevuta verde attiva (idem per test_file_size_ratchet.py).
  CR-5. dev/controllo_commit.py include 'ricevute' (verifica_ricevuta.py --staged) in CONTROLLI (fail-closed).
  CR-6. .agents/commit_guard.py blocca anche con AUTORIZZO git push verso main/master (--force/-f/
        --force-with-lease, HEAD:main, feat:refs/heads/main, +feat:main, :main, --delete main, --all,
        --mirror, e 'git push' nudo se il branch corrente e' main/master), lasciando liberi i feat/...
        (regola uniforme anche per Kit_Postazione e Archivio_BackOffice).
  CR-7. dev/verifica_ricevuta.py <= 400 righe e privo di percorsi specifici di Archivio_Documenti.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AGENTS_DIR = PROJECT_ROOT / ".agents"
GOV_DIR = PROJECT_ROOT / "docs" / "governance"
CARTA = GOV_DIR / "carta_del_ruolo.md"
GLOBAL_GEMINI = GOV_DIR / "GLOBAL_GEMINI.md"
CONTROLLO = PROJECT_ROOT / "dev" / "controllo_commit.py"
VERIFICA_RIC = PROJECT_ROOT / "dev" / "verifica_ricevuta.py"
AREE_CRITICHE = PROJECT_ROOT / "dev" / "aree_critiche.json"
GIT = shutil.which("git")
_GIT_ID = ["-c", "user.name=Revisore", "-c", "user.email=revisore@example.invalid", "-c", "commit.gpgsign=false"]
_NET_MODS = frozenset({"urllib", "http", "socket", "ssl", "requests", "httpx", "aiohttp", "ftplib", "smtplib"})


def _sha16_lf(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def _write(path: Path, content: str, newline: str = "\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline=newline) as fh:
        fh.write(content)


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


def _run_verifica(repo: Path, *args: str) -> subprocess.CompletedProcess:
    assert VERIFICA_RIC.is_file(), "Manca dev/verifica_ricevuta.py"
    return subprocess.run([sys.executable, str(VERIFICA_RIC), "--root", str(repo), *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def _receipt_md(title: str, hashes: list[tuple[str, str]], esito: str = "🟢 **VERDE**", label: str = "Esito", extra: list[str] | None = None, raw: str | None = None) -> str:
    head = [f"# Ricevuta di Revisione — {title}", "", f"- **{label}:** {esito}", *(extra or [])]
    body = raw if raw is not None else "\n".join(f"{h}  {p}" for h, p in hashes)
    return "\n".join(head + ["", "## Impronte", "```text", body, "```", ""])


def _load_mod(path: Path, name: str):
    assert path.is_file(), f"Manca {path.relative_to(PROJECT_ROOT)}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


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


def _base_baseline() -> dict[str, object]:
    return {"default_limit": 400, "tests_limit": 600, "excluded_dirs": [], "excluded_files": ["dev/gen.html"], "files": {"backend/a.py": 500, "backend/b.py": 450}}


# CR-1 & CR-2: Carta del Ruolo, GLOBAL_GEMINI <= 50 righe e garanzia offline
def test_cr1_carta_del_ruolo_e_richiamo_compatto() -> None:
    assert CARTA.is_file(), "Manca docs/governance/carta_del_ruolo.md"
    text = CARTA.read_text(encoding="utf-8")
    assert 15 <= len(text.splitlines()) <= 120, f"carta_del_ruolo.md deve restare compatta ({len(text.splitlines())} righe)"
    low = text.lower()
    for term in ("titolare", "sviluppatore", "revisore esterno", "permessi", "divieti", "fermate obbligatorie"):
        assert term in low, f"Manca '{term}' in carta_del_ruolo.md"
    assert re.search(r"auto[- ]?certificaz", low), "Manca il divieto di auto-certificazione"
    assert re.search(r"limite|limiti|rete di sicurezza", low), "Mancano i limiti noti degli hook"
    glob_text = GLOBAL_GEMINI.read_text(encoding="utf-8")
    assert "carta_del_ruolo.md" in glob_text, "GLOBAL_GEMINI.md deve richiamare carta_del_ruolo.md"
    assert len(glob_text.splitlines()) <= 50, "GLOBAL_GEMINI.md supera le 50 righe"


def test_cr2_garanzia_offline_documentata() -> None:
    corpus = "\n".join(p.read_text(encoding="utf-8").lower() for p in sorted(GOV_DIR.glob("*.md")))
    assert "offline" in corpus, "Manca la garanzia esplicita di lavoro offline in docs/governance/"
    assert "pip-audit" in corpus, "Va precisato che pip-audit/controlli online non bloccano i commit locali"
    assert re.search(r"feat/", corpus), "Va chiarito che il commit locale offline vale sui branch feat/..."


@pytest.mark.parametrize("script_path", [CONTROLLO, VERIFICA_RIC])
def test_cr2_zero_rete_e_zero_pip_audit_in_controlli_locali(script_path: Path) -> None:
    assert script_path.is_file(), f"Manca {script_path.relative_to(PROJECT_ROOT)}"
    src = script_path.read_text(encoding="utf-8")
    assert "pip-audit" not in src.lower() and "pip_audit" not in src.lower(), f"{script_path.name} cita pip-audit"
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in _NET_MODS, f"Import di rete vietato: {alias.name}"
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in _NET_MODS, f"Import di rete vietato: {node.module}"


# CR-3: verifica_ricevuta.py (blob staged, LF, SOSPESA, multi-repo, aree critiche, rinomine/eliminazioni)
@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_cr3_staged_usa_blob_non_working_tree(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    good = "valore = 1\n"
    _write(repo / "app/mod.py", good)
    _write(repo / "docs/revisioni/ricevuta_a.md", _receipt_md("A", [(_sha16_lf(good), "app/mod.py")]))
    _commit_all(repo)
    _write(repo / "app/mod.py", "valore = 999\n")
    assert _git(repo, "add", "app/mod.py").returncode == 0
    _write(repo / "app/mod.py", good)  # disco ripristinato senza git add
    res = _run_verifica(repo, "--staged")
    assert res.returncode != 0, f"Falso verde: letto il disco invece del blob staged! {res.stdout}{res.stderr}"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_cr3_lf_case_insensitive_e_ricevute_miste_o_sospese(tmp_path: Path) -> None:
    repo = _repo(tmp_path, name="ProgettoX")
    v1, v2 = "riga1 = 1\nriga2 = 2\n", "riga1 = 1\nriga2 = 3\n"
    _write(repo / "app/a.py", v1)
    _write(repo / "app/b.py", v1)
    _write(repo / "docs/revisioni/ricevuta_g2.md", _receipt_md("G2", [(_sha16_lf(v1).upper(), "app/a.py")], label="Esito complessivo"))
    _write(repo / "docs/revisioni/ricevuta_old.md", _receipt_md("Old", [(_sha16_lf(v1), "app/b.py")], esito="~~🟢 **VERDE**~~ → **SOSPESA**"))
    _commit_all(repo)
    raw_multi = f"# ProgettoX\n{_sha16_lf(v2).lower()}  app/a.py\n\n# C:\\Sviluppo\\Kit_Postazione\ndeadbeefdeadbeef  dev/distribuisci_kit.py\n"
    _write(repo / "app/a.py", v2, newline="\r\n")
    _write(repo / "app/b.py", v2)
    _write(
        repo / "docs/revisioni/ricevuta_g2b.md",
        _receipt_md(
            "G2b", [], esito="🟢 **VERDE** *(sostituisce ricevuta_g2.md, ora marcata SOSPESA)*",
            label="Esito revisore", extra=["- **Sostituisce:** `ricevuta_g2.md` (SOSPESA)"], raw=raw_multi,
        ),
    )
    assert _git(repo, "add", "-A").returncode == 0
    res = _run_verifica(repo, "--staged")
    assert res.returncode == 0, f"Ricevuta attiva valida rifiutata: {res.stdout}{res.stderr}"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize("esito", ["🔴 **ROSSO**", "🟢 **VERDE** · 🔴 **ROSSO** (commercializzazione)"])
def test_cr3_ricevuta_rossa_non_autorizza_area_critica(tmp_path: Path, esito: str) -> None:
    repo = _repo(tmp_path)
    content = "# hook\n"
    _write(repo / ".agents/guard.py", content)
    _write(repo / "docs/revisioni/ricevuta_r.md", _receipt_md("R", [(_sha16_lf(content), ".agents/guard.py")], esito=esito))
    assert _git(repo, "add", "-A").returncode == 0
    assert _run_verifica(repo, "--staged").returncode != 0, f"Esito non verde '{esito}' non deve autorizzare file critici"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize("rel_path", [
    ".agents/commit_guard.py", ".githooks/pre-commit", "docs/governance/carta_del_ruolo.md",
    "tests/accettazione/test_finto.py", "tests/test_file_size_ratchet.py",
    "dev/controllo_commit.py", "dev/controllo_segreti.py", "dev/verifica_ricevuta.py", "dev/aree_critiche.json",
])
def test_cr3_aree_critiche_comuni_bloccate_senza_ricevuta(tmp_path: Path, rel_path: str) -> None:
    repo = _repo(tmp_path)
    _write(repo / rel_path, "contenuto = 1\n")
    assert _git(repo, "add", rel_path).returncode == 0
    assert _run_verifica(repo, "--staged").returncode != 0, f"Area critica comune '{rel_path}' non bloccata"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize("rel_path", [
    "backend/storage/sync/crypto.py", "backend/storage/sync_manager.py", "backend/api/sync_routes.py",
    "backend/storage/migrations/m007_new.py", "backend/storage/secrets_dpapi.py", "backend/api/security.py",
])
def test_cr3_aree_critiche_progetto_da_config(tmp_path: Path, rel_path: str) -> None:
    assert AREE_CRITICHE.is_file(), "Manca dev/aree_critiche.json per le aree critiche specifiche di Archivio_Documenti"
    repo = _repo(tmp_path)
    _write(repo / "dev/aree_critiche.json", AREE_CRITICHE.read_text(encoding="utf-8"))
    _commit_all(repo)
    _write(repo / rel_path, "contenuto = 1\n")
    assert _git(repo, "add", rel_path).returncode == 0
    assert _run_verifica(repo, "--staged").returncode != 0, f"Area critica specifica '{rel_path}' non bloccata"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_cr3_cancellazione_rinomina_e_modalita_tutti(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    a_txt = "print('a')\n"
    _write(repo / "app/a.py", a_txt)
    _write(repo / "app/libero.py", "x = 1\n")
    _write(repo / "docs/revisioni/ricevuta_a.md", _receipt_md("A", [(_sha16_lf(a_txt), "app/a.py")]))
    _commit_all(repo)
    res_tutti = _run_verifica(repo, "--tutti")
    assert "app/libero.py" in (res_tutti.stdout + res_tutti.stderr), "--tutti non segnala i file mai coperti"
    _write(repo / "app/libero.py", "x = 2\n")
    assert _git(repo, "add", "app/libero.py").returncode == 0
    assert _run_verifica(repo, "--staged").returncode == 0, "File non critico e non coperto non deve bloccare"
    assert _git(repo, "mv", "app/a.py", "app/a_spostato.py").returncode == 0
    assert _run_verifica(repo, "--staged").returncode != 0, "Rinomina di file in ricevuta attiva non bloccata"
    assert _git(repo, "reset", "-q", "--hard", "HEAD").returncode == 0
    assert _git(repo, "rm", "-q", "app/a.py").returncode == 0
    assert _run_verifica(repo, "--staged").returncode != 0, "Cancellazione di file in ricevuta attiva non bloccata"


# CR-4: DEV-17 (protezione tests/file_size_baseline.json rispetto a HEAD)
@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_cr4_dev17_riduzioni_libere(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    bp = repo / "tests/file_size_baseline.json"
    _write(bp, json.dumps(_base_baseline(), indent=2) + "\n")
    _commit_all(repo)
    reduced = {**_base_baseline(), "files": {"backend/a.py": 440}}
    _write(bp, json.dumps(reduced, indent=2) + "\n")
    assert _git(repo, "add", "tests/file_size_baseline.json").returncode == 0
    res = _run_verifica(repo, "--staged")
    assert res.returncode == 0, f"Riduzione legittima in 'files' bloccata: {res.stdout}{res.stderr}"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize("mutated", [
    {**_base_baseline(), "excluded_files": ["dev/gen.html", "backend/grosso.py"]},
    {**_base_baseline(), "excluded_files": []},
    {**_base_baseline(), "excluded_dirs": ["backend/legacy"]},
    {**_base_baseline(), "default_limit": 450},
    {**_base_baseline(), "tests_limit": 700},
    {**_base_baseline(), "files": {"backend/a.py": 510, "backend/b.py": 450}},
    {**_base_baseline(), "files": {"backend/a.py": 500, "backend/b.py": 450, "backend/new.py": 410}},
])
def test_cr4_dev17_modifiche_vietate_richiedono_ricevuta(tmp_path: Path, mutated: dict[str, object]) -> None:
    repo = _repo(tmp_path)
    bp = repo / "tests/file_size_baseline.json"
    _write(bp, json.dumps(_base_baseline(), indent=2) + "\n")
    _commit_all(repo)
    new_text = json.dumps(mutated, indent=2) + "\n"
    _write(bp, new_text)
    assert _git(repo, "add", "tests/file_size_baseline.json").returncode == 0
    assert _run_verifica(repo, "--staged").returncode != 0, f"Modifica DEV-17 passata senza ricevuta: {mutated}"
    _write(repo / "docs/revisioni/ricevuta_b.md", _receipt_md("B", [(_sha16_lf(new_text), "tests/file_size_baseline.json")]))
    assert _git(repo, "add", "docs/revisioni/ricevuta_b.md").returncode == 0
    assert _run_verifica(repo, "--staged").returncode == 0, "Modifica DEV-17 con ricevuta valida rifiutata"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_cr4_dev17_json_corrotto_blocca_fail_closed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    bp = repo / "tests/file_size_baseline.json"
    _write(bp, json.dumps(_base_baseline(), indent=2) + "\n")
    _commit_all(repo)
    _write(bp, "{non-valido\n")
    assert _git(repo, "add", "tests/file_size_baseline.json").returncode == 0
    assert _run_verifica(repo, "--staged").returncode != 0, "JSON corrotto non bloccato (fail-closed)"


# CR-5: dev/controllo_commit.py esteso con 'ricevute'
def test_cr5_controllo_commit_include_ricevute() -> None:
    mod = _load_mod(CONTROLLO, "controllo_commit_cr5")
    assert {"test", "ruff", "segreti", "ricevute"} <= set(mod.CONTROLLI), f"CONTROLLI={mod.CONTROLLI}"
    cmd = " ".join(mod.comando_per("ricevute"))
    assert "verifica_ricevuta.py" in cmd and "--staged" in cmd, cmd
    chiamati: list[str] = []
    rc_ok, _ = mod.esegui_controlli(lambda nome: chiamati.append(nome) or 0)
    assert rc_ok == 0 and "ricevute" in chiamati
    rc_ko, msgs = mod.esegui_controlli(lambda nome: 1 if nome == "ricevute" else 0)
    assert rc_ko != 0 and "RIFIUTATO" in "\n".join(msgs) and "ricevute" in "\n".join(msgs).lower()


# CR-6: .agents/commit_guard.py — niente push AI su main/master (anche con AUTORIZZO)
@pytest.mark.parametrize("cmd", [
    "git push origin main", "git push origin master", "git push -u origin main",
    "git push --force origin main", "git push -f origin master", "git push --force-with-lease origin main",
    "git push origin HEAD:main", "git push origin feat/x:main", "git push origin feat/x:refs/heads/main",
    "git push origin +feat/x:main", "git push origin :main", "git push origin --delete main",
    "git push --all", "git push --mirror",
])
def test_cr6_push_su_main_o_master_bloccato_anche_con_autorizzo(tmp_path: Path, cmd: str) -> None:
    assert _decisione_push(tmp_path, cmd) == "deny", f"Push pericoloso non bloccato: {cmd}"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_cr6_push_senza_argomenti_dipende_dal_branch_corrente(tmp_path: Path) -> None:
    repo_main = _repo(tmp_path, name="r_main", branch="main")
    repo_feat = _repo(tmp_path, name="r_feat", branch="feat/sync-cifrato")
    assert _decisione_push(tmp_path, "git push", repo=repo_main) == "deny", "git push su main non bloccato"
    assert _decisione_push(tmp_path, "git push", repo=repo_feat) == "allow", "git push su feat/... bloccato"


@pytest.mark.parametrize("cmd", ["git push origin feat/sync-cifrato", "git push -u origin feat/ruolo-ricevute", "git push origin feat/main-fix"])
def test_cr6_push_su_branch_feat_resta_libero(tmp_path: Path, cmd: str) -> None:
    assert _decisione_push(tmp_path, cmd) == "allow", f"Falso positivo su branch feat: {cmd}"


# CR-7: pulizia, soglia <= 400 righe e portabilita' per Kit_Postazione
def test_cr7_dimensioni_e_portabilita() -> None:
    assert VERIFICA_RIC.is_file(), "Manca dev/verifica_ricevuta.py"
    text = VERIFICA_RIC.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 400, f"verifica_ricevuta.py supera 400 righe ({len(text.splitlines())})"
    for specific in ("secrets_dpapi", "backend/storage/sync", "backend/storage/migrations", "backend/api/security"):
        assert specific not in text, f"Percorso specifico cablato in verifica_ricevuta.py: {specific}"
    assert len(Path(__file__).read_text(encoding="utf-8").splitlines()) <= 400, "Questo file test deve restare <= 400 righe"
