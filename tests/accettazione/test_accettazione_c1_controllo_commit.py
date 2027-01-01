"""Test di accettazione del revisore esterno - Blocco C1 (controllo automatico prima di ogni commit).

Autore: RUOLO REVISORE (chat separata, Claude Opus 5.5 High), 2027-01-01.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test errato
si ferma e chiede all'utente.

Problema verificato sul disco (2027-01-01): nessun hook Git attivo (.git/hooks senza script, core.hooksPath
vuoto). Un commit con test rossi, errori Ruff o segreti in chiaro oggi PASSA. Inoltre il lucchetto .agents/
risponde "force_ask" (click di conferma) ai comandi che modificano file senza AUTORIZZO, in contrasto con la
regola scritta "il click su Proceed non vale mai".

Criteri d'ufficio (approvati dall'utente con AUTORIZZO, 2027-01-01 19:18):
  C1. Un commit con anche un solo test rosso viene RIFIUTATO con messaggio in italiano.
  C2. Idem se Ruff segnala errori o l'anti-segreti (check_ambiente.py --controllo-segreti) trova qualcosa.
  C3. Con tutto verde il commit passa senza domande.
  C4. Una chat AI non puo' saltare il controllo: --no-verify / -n e modifiche a core.hooksPath bloccati
      dal lucchetto anche con AUTORIZZO.
  C5. Decisione utente 2027-01-01 19:16 ("1 CONSIGLIATO"): il lucchetto BLOCCA (deny) invece di chiedere il
      click. Nessun "force_ask"/"ask" resta nei lucchetti.
  C6. Il controllo funziona su entrambi i PC: check_ambiente.py lo verifica e l'installazione e' uno script
      con --dry-run di default e --write esplicito.

Contratto tecnico minimo (scelto dal revisore per poter scrivere test deterministici):
  - .githooks/pre-commit : script sh (prima riga "#!/bin/sh", fine riga LF) che lancia
    dev/controllo_commit.py (con .venv se presente, altrimenti python di sistema) e ne propaga il codice
    di uscita. Se lo script manca o fallisce, il commit e' rifiutato (fail-closed).
  - dev/controllo_commit.py :
      CONTROLLI                      -> tupla ordinata di nomi che contiene "test", "ruff", "segreti"
      comando_per(nome) -> list[str] -> comando reale di ciascun controllo
      esegui_controlli(esecutore)    -> (codice_uscita, messaggi); esecutore(nome) -> returncode
      installa(root, write) -> int   -> imposta core.hooksPath=.githooks solo con write=True
  - dev/check_ambiente.py : verifica_controllo_commit(root) -> (bool, messaggio), usata da --verifica.
  - Nessuna "via di fuga" tramite variabili d'ambiente (parole SKIP/SALTA/BYPASS/NO_VERIFY vietate nei due file).
"""

from __future__ import annotations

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
PRE_COMMIT = PROJECT_ROOT / ".githooks" / "pre-commit"
CONTROLLO = PROJECT_ROOT / "dev" / "controllo_commit.py"
CHECK_AMB = PROJECT_ROOT / "dev" / "check_ambiente.py"
REGOLE = PROJECT_ROOT / "docs" / "governance" / "regole_sviluppo_standard.md"

GIT = shutil.which("git")
_GIT_ID = ["-c", "user.name=Revisore", "-c", "user.email=revisore@example.invalid", "-c", "commit.gpgsign=false"]


def _load(path: Path, name: str):
    assert path.is_file(), f"Manca {path.relative_to(PROJECT_ROOT)}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [GIT, *_GIT_ID, *args], cwd=str(repo), capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False,
    )


def _repo_temp(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    assert _git(repo, "init", "-q").returncode == 0
    return repo


# ------------------------------------------------------------------------------------------------------------
# C1-C3. Script pre-commit e logica dei controlli
# ------------------------------------------------------------------------------------------------------------

def test_pre_commit_sh_valido_e_collegato() -> None:
    assert PRE_COMMIT.is_file(), "Manca .githooks/pre-commit (versionato nel repo)"
    raw = PRE_COMMIT.read_bytes()
    assert b"\r\n" not in raw, "pre-commit deve avere fine riga LF: con CRLF sh di Git for Windows fallisce"
    text = raw.decode("utf-8")
    assert text.startswith("#!/bin/sh"), "Prima riga obbligatoria: #!/bin/sh"
    assert "dev/controllo_commit.py" in text


def test_nessuna_via_di_fuga_da_variabili_ambiente() -> None:
    for path in (PRE_COMMIT, CONTROLLO):
        assert path.is_file(), f"Manca {path.relative_to(PROJECT_ROOT)}"
        text = path.read_text(encoding="utf-8")
        found = re.findall(r"SKIP|SALTA|BYPASS|NO_VERIFY", text, re.IGNORECASE)
        assert not found, f"{path.name}: possibile via di fuga {found}"


def test_controlli_reali_test_ruff_segreti() -> None:
    mod = _load(CONTROLLO, "controllo_commit_acc")
    nomi = tuple(mod.CONTROLLI)
    for obbligatorio in ("test", "ruff", "segreti"):
        assert obbligatorio in nomi, f"Controllo mancante: {obbligatorio}"
    cmd_test = " ".join(mod.comando_per("test"))
    assert "pytest" in cmd_test and "-q" in cmd_test, cmd_test
    cmd_ruff = " ".join(mod.comando_per("ruff"))
    assert "ruff" in cmd_ruff and "check" in cmd_ruff, cmd_ruff
    cmd_seg = " ".join(mod.comando_per("segreti"))
    assert "check_ambiente.py" in cmd_seg and "--controllo-segreti" in cmd_seg, cmd_seg


def test_tutto_verde_commit_accettato() -> None:
    mod = _load(CONTROLLO, "controllo_commit_acc")
    chiamati: list[str] = []

    def esecutore(nome: str) -> int:
        chiamati.append(nome)
        return 0

    codice, _messaggi = mod.esegui_controlli(esecutore)
    assert codice == 0
    assert set(chiamati) >= {"test", "ruff", "segreti"}, f"Controlli non eseguiti: {chiamati}"


@pytest.mark.parametrize("rosso", ["test", "ruff", "segreti"])
def test_un_solo_controllo_rosso_rifiuta(rosso: str) -> None:
    mod = _load(CONTROLLO, "controllo_commit_acc")
    codice, messaggi = mod.esegui_controlli(lambda nome: 1 if nome == rosso else 0)
    assert codice != 0, f"Commit NON rifiutato con '{rosso}' rosso"
    testo = "\n".join(messaggi)
    assert "RIFIUTATO" in testo, f"Messaggio non in linguaggio da ufficio: {testo!r}"
    assert rosso in testo.lower(), f"Il messaggio non dice quale controllo e' rosso: {testo!r}"


def test_errore_imprevisto_rifiuta_fail_closed() -> None:
    mod = _load(CONTROLLO, "controllo_commit_acc")

    def esecutore(nome: str) -> int:
        raise OSError("interprete mancante")

    try:
        codice, _ = mod.esegui_controlli(esecutore)
    except Exception:  # noqa: BLE001 - anche un'eccezione non gestita fa fallire l'hook
        return
    assert codice != 0, "Con errore imprevisto il commit deve essere rifiutato"


# ------------------------------------------------------------------------------------------------------------
# C1-C3 end-to-end: Git esegue davvero .githooks/pre-commit su Windows e ne rispetta l'esito
# ------------------------------------------------------------------------------------------------------------

def _prepara_repo_con_hook(tmp_path: Path, script_finto: str | None) -> Path:
    repo = _repo_temp(tmp_path)
    (repo / ".githooks").mkdir()
    shutil.copyfile(PRE_COMMIT, repo / ".githooks" / "pre-commit")
    assert _git(repo, "config", "core.hooksPath", ".githooks").returncode == 0
    if script_finto is not None:
        (repo / "dev").mkdir()
        (repo / "dev" / "controllo_commit.py").write_text(script_finto, encoding="utf-8")
    (repo / "a.txt").write_text("x\n", encoding="utf-8")
    assert _git(repo, "add", "a.txt").returncode == 0
    return repo


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
@pytest.mark.parametrize(
    ("script_finto", "atteso_ok"),
    [
        ("import sys\nsys.exit(0)\n", True),
        ("import sys\nprint('RIFIUTATO: test rossi')\nsys.exit(1)\n", False),
        (None, False),  # script mancante -> fail-closed
    ],
)
def test_git_rispetta_esito_pre_commit(tmp_path: Path, script_finto: str | None, atteso_ok: bool) -> None:
    assert PRE_COMMIT.is_file(), "Manca .githooks/pre-commit"
    repo = _prepara_repo_con_hook(tmp_path, script_finto)
    res = _git(repo, "commit", "-m", "prova")
    head = _git(repo, "rev-parse", "--verify", "-q", "HEAD")
    if atteso_ok:
        assert res.returncode == 0 and head.returncode == 0, res.stdout + res.stderr
    else:
        assert res.returncode != 0, "Commit accettato nonostante controllo rosso o mancante"
        assert head.returncode != 0, "HEAD creato: il commit e' passato"


# ------------------------------------------------------------------------------------------------------------
# C4-C5. Lucchetto .agents/: niente --no-verify, niente core.hooksPath, niente click di conferma
# ------------------------------------------------------------------------------------------------------------

def _hook_mod():
    if str(AGENTS_DIR) not in sys.path:
        sys.path.insert(0, str(AGENTS_DIR))
    import hook_pre_tool_use  # noqa: PLC0415

    return hook_pre_tool_use


def _transcript(tmp_path: Path, first: str) -> Path:
    path = tmp_path / "transcript.jsonl"
    events = [
        {"type": "USER_INPUT", "content": f"<USER_REQUEST>\n{first}\n</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "model": "gemini-4-helium-xhigh", "tool_calls": []},
    ]
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    return path


def _decisione(tmp_path: Path, cmd: str, last_input: str, first: str = "APRI SESSIONE") -> str:
    mod = _hook_mod()
    res = mod.evaluate_pre_tool_use({
        "transcriptPath": str(_transcript(tmp_path, first)),
        "lastUserInput": last_input,
        "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
    })
    return str(res.get("decision"))


_SALTA_CONTROLLO = [
    "git commit --no-verify -m prova",
    "git commit -n -m prova",
    "git commit -nm prova",
    "git commit -am prova --no-verify",
    "git push --no-verify origin feat/sync-cifrato",
    "git -c core.hooksPath=NUL commit -m prova",
    "git config core.hooksPath .git/hooks",
    "git config --local core.hooksPath \"\"",
    "git config --unset core.hooksPath",
]


@pytest.mark.parametrize("cmd", _SALTA_CONTROLLO)
def test_ai_non_puo_saltare_controllo_neanche_con_autorizzo(tmp_path: Path, cmd: str) -> None:
    assert _decisione(tmp_path, cmd, "AUTORIZZO") == "deny", f"Non bloccato con AUTORIZZO: {cmd}"


_MUTAZIONI = [
    "Set-Content foo.txt 'x'",
    "Remove-Item old.py",
    "git commit -m prova",
    "git push origin feat/sync-cifrato",
    "echo test > out.txt",
]


@pytest.mark.parametrize("cmd", _MUTAZIONI)
def test_senza_autorizzo_blocco_non_click(tmp_path: Path, cmd: str) -> None:
    assert _decisione(tmp_path, cmd, "Procedi") == "deny", f"Atteso deny (non click) per: {cmd}"
    assert _decisione(tmp_path, cmd, "AUTORIZZO dev/x.py") == "deny", f"AUTORIZZO a file non basta: {cmd}"
    assert _decisione(tmp_path, cmd, "AUTORIZZO") == "allow", f"Con AUTORIZZO deve passare: {cmd}"


def test_registro_chat_mancante_blocca(tmp_path: Path) -> None:
    mod = _hook_mod()
    res = mod.evaluate_pre_tool_use({
        "transcriptPath": str(tmp_path / "inesistente.jsonl"),
        "lastUserInput": "AUTORIZZO",
        "toolCall": {"name": "run_command", "args": {"CommandLine": "Remove-Item old.py"}},
    })
    assert res.get("decision") == "deny", res


def test_sola_lettura_resta_libera(tmp_path: Path) -> None:
    for cmd in ("git status --short", "pytest -q", "git config --get core.hooksPath", "git log --oneline -3"):
        assert _decisione(tmp_path, cmd, "Controlla") == "allow", f"Falso positivo: {cmd}"


def test_nessun_click_di_conferma_nei_lucchetti() -> None:
    for py in sorted(AGENTS_DIR.glob("*.py")):
        text = py.read_text(encoding="utf-8")
        assert "force_ask" not in text, f"{py.name}: resta un 'force_ask' (click), vietato dalla decisione C5"
        assert not re.search(r"[\"']decision[\"']\s*:\s*[\"']ask[\"']", text), f"{py.name}: resta un 'ask'"


# ------------------------------------------------------------------------------------------------------------
# C6. Installazione con --dry-run di default e verifica su entrambi i PC
# ------------------------------------------------------------------------------------------------------------

@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_installa_dry_run_poi_write(tmp_path: Path) -> None:
    mod = _load(CONTROLLO, "controllo_commit_acc")
    repo = _repo_temp(tmp_path)
    (repo / ".githooks").mkdir()
    shutil.copyfile(PRE_COMMIT, repo / ".githooks" / "pre-commit")

    assert mod.installa(repo, write=False) == 0
    assert _git(repo, "config", "--get", "core.hooksPath").stdout.strip() == "", "Il dry-run ha scritto!"

    assert mod.installa(repo, write=True) == 0
    assert _git(repo, "config", "--get", "core.hooksPath").stdout.strip().rstrip("/") == ".githooks"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_check_ambiente_segnala_controllo_mancante(tmp_path: Path) -> None:
    mod = _load(CHECK_AMB, "check_ambiente_acc")
    repo = _repo_temp(tmp_path)
    ok, msg = mod.verifica_controllo_commit(repo)
    assert ok is False and msg, "PC senza controllo commit non segnalato"

    (repo / ".githooks").mkdir()
    shutil.copyfile(PRE_COMMIT, repo / ".githooks" / "pre-commit")
    assert _git(repo, "config", "core.hooksPath", ".githooks").returncode == 0
    ok2, _ = mod.verifica_controllo_commit(repo)
    assert ok2 is True


def test_check_ambiente_verifica_lo_usa() -> None:
    text = CHECK_AMB.read_text(encoding="utf-8")
    assert text.count("verifica_controllo_commit(") >= 2, "Definita ma non richiamata da --verifica"


@pytest.mark.skipif(GIT is None, reason="git non disponibile")
def test_questo_pc_ha_il_controllo_attivo() -> None:
    """Rosso finche' su QUESTO PC non si lancia: python dev/controllo_commit.py --installa --write."""
    mod = _load(CHECK_AMB, "check_ambiente_acc")
    ok, msg = mod.verifica_controllo_commit(PROJECT_ROOT)
    assert ok is True, f"Controllo commit non attivo su questo PC: {msg}"


def test_regola_scritta_documenta_il_lucchetto() -> None:
    text = REGOLE.read_text(encoding="utf-8")
    assert "controllo_commit.py" in text, "regole_sviluppo_standard.md non documenta il controllo commit"
    assert "--no-verify" in text, "Manca la nota sul limite --no-verify (solo umano, bloccato alle chat AI)"
