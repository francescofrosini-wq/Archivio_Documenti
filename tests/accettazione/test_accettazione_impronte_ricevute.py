"""Test di accettazione del revisore esterno — comando `--impronta` e trappole del lettore ricevute.

Autore: RUOLO REVISORE (chat separata, Claude Opus High), 2027-01-02.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli. Se un test sembra
sbagliato ci si ferma e si chiede all'utente (GLOBAL_GEMINI.md par. 3).

Criteri d'ufficio approvati dall'utente (I1-I8):
  I1. `python dev/verifica_ricevuta.py --impronta <file> [<file> ...]` stampa su stdout SOLO righe
      `<16 hex>  <percorso relativo alla radice del repository>` (due spazi), pronte da incollare.
  I2. L'impronta stampata e' identica a quella che `--staged` calcola al commit (contenuto normalizzato LF),
      anche per file con fine riga Windows (CRLF): incollata in una ricevuta VERDE, il commit passa.
  I3. File mancante o fuori dal repository: messaggio chiaro in italiano, nessuna impronta per quel file,
      codice di uscita diverso da 0 (gli altri file validi vengono comunque stampati).
  I4. Sola lettura: nessun file creato/modificato e nessun cambio allo stato Git.
  I5. `dev/verifica_ricevuta.py` resta <= 400 righe; ogni modulo locale `dev/*.py` importato dallo script
      resta <= 400 righe ed e' AREA CRITICA (modificarlo senza ricevuta verde deve essere bloccato).
  I6. `docs/governance/template_ricevuta_revisione.md` spiega di usare `--impronta` (calcolo normalizzato LF).
  I7. `--tutti`: se l'impronta attesa coincide con la versione CRLF del contenuto, la riga di rifiuto lo dice
      ("fine riga"); resta comunque un rifiuto (fail-closed). Nessuna nota "fine riga" per modifiche reali.
  I8. Trappole del lettore: (a) una ricevuta con la parola "impronte" nel titolo viene letta correttamente;
      (b) se in una ricevuta VERDE attiva una sezione del blocco impronte viene ignorata per etichetta `#`
      di un altro repository, `--tutti` stampa un AVVISO con il nome della ricevuta e l'etichetta ignorata.
"""

from __future__ import annotations

import ast
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
VERIFICA_RIC = PROJECT_ROOT / "dev" / "verifica_ricevuta.py"
TEMPLATE = PROJECT_ROOT / "docs" / "governance" / "template_ricevuta_revisione.md"
GIT = shutil.which("git")
_GIT_ID = ["-c", "user.name=Revisore", "-c", "user.email=revisore@example.invalid", "-c", "commit.gpgsign=false"]
_RIGA_IMPRONTA = re.compile(r"^([0-9a-fA-F]{16})  (\S.*)$")

pytestmark = pytest.mark.skipif(GIT is None, reason="git non disponibile")


def _sha16(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([GIT, *_GIT_ID, *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def _repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    assert _git(repo, "init", "-q").returncode == 0
    assert _git(repo, "checkout", "-q", "-b", "feat/prova").returncode == 0
    assert _git(repo, "config", "core.autocrlf", "false").returncode == 0
    _write_bytes(repo / "LEGGIMI.txt", b"base\n")
    _commit_all(repo)
    return repo


def _commit_all(repo: Path, msg: str = "base") -> None:
    assert _git(repo, "add", "-A").returncode == 0
    res = _git(repo, "commit", "-q", "-m", msg)
    assert res.returncode == 0, res.stdout + res.stderr


def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    assert VERIFICA_RIC.is_file(), "Manca dev/verifica_ricevuta.py"
    return subprocess.run([sys.executable, str(VERIFICA_RIC), *args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def _righe_stdout(res: subprocess.CompletedProcess) -> list[str]:
    return [r for r in res.stdout.splitlines() if r.strip()]


def _receipt(title: str, righe_impronte: list[str], esito: str = "🟢 **VERDE**") -> bytes:
    testo = "\n".join([
        f"# Ricevuta di Revisione — {title}", "", f"- **Esito:** {esito}", "",
        "## 4. Impronte dei file revisionati", "```text", *righe_impronte, "```", "",
    ])
    return testo.encode("utf-8")


def _stato_git(repo: Path) -> tuple[str, str]:
    return _git(repo, "status", "--porcelain", "--untracked-files=all").stdout, _git(repo, "diff", "--cached", "--name-status").stdout


# ---------------------------------------------------------------- I1 / I2


def test_i1_formato_riga_pronta_da_incollare(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    contenuto = b"print('ciao')\n"
    _write_bytes(repo / "dev" / "a.py", contenuto)
    res = _run(repo, "--impronta", "dev/a.py")
    assert res.returncode == 0, res.stdout + res.stderr
    righe = _righe_stdout(res)
    assert len(righe) == 1, f"stdout deve contenere solo la riga impronta: {res.stdout!r}"
    m = _RIGA_IMPRONTA.match(righe[0])
    assert m, f"Formato atteso '<16 hex>  <percorso>': {righe[0]!r}"
    assert m.group(1).lower() == _sha16(contenuto)
    assert m.group(2) == "dev/a.py"


def test_i1_piu_file_percorso_assoluto_e_sottocartella(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / "sub" / "b.txt", b"bravo\n")
    _write_bytes(repo / "c.txt", b"charlie\n")
    res = _run(repo / "sub", "--impronta", "b.txt", str(repo / "c.txt"))
    assert res.returncode == 0, res.stdout + res.stderr
    righe = _righe_stdout(res)
    assert all(_RIGA_IMPRONTA.match(r) for r in righe), res.stdout
    percorsi = [_RIGA_IMPRONTA.match(r).group(2) for r in righe]
    assert percorsi == ["sub/b.txt", "c.txt"], "Percorsi relativi alla radice del repository, nell'ordine dato"


def test_i2_crlf_uguale_a_calcolo_staged_e_commit_passa(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    crlf = b"riga uno\r\nriga due\r\n"
    _write_bytes(repo / ".agents" / "critico.py", crlf)
    res = _run(repo, "--impronta", ".agents/critico.py")
    assert res.returncode == 0, res.stdout + res.stderr
    riga = _righe_stdout(res)[0]
    hx = _RIGA_IMPRONTA.match(riga).group(1).lower()
    assert hx == _sha16(crlf.replace(b"\r\n", b"\n")), "Impronta sul contenuto normalizzato LF"
    assert hx != _sha16(crlf), "Non deve essere l'impronta dei byte CRLF grezzi"
    _write_bytes(repo / "docs" / "revisioni" / "ricevuta_x.md", _receipt("Prova I2", [riga]))
    assert _git(repo, "add", "-A").returncode == 0
    staged = _run(repo, "--staged")
    assert staged.returncode == 0, "La riga incollata tale e quale deve far passare --staged: " + staged.stdout + staged.stderr


# ---------------------------------------------------------------- I3


def test_i3_file_mancante(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / "ok.txt", b"ok\n")
    res = _run(repo, "--impronta", "ok.txt", "non_esiste.py")
    assert res.returncode != 0
    righe = _righe_stdout(res)
    assert len(righe) == 1 and _RIGA_IMPRONTA.match(righe[0]), f"Stampa solo i file validi: {res.stdout!r}"
    assert _RIGA_IMPRONTA.match(righe[0]).group(2) == "ok.txt"
    err = res.stderr.lower()
    assert "non_esiste.py" in err and any(k in err for k in ("mancante", "non trovato", "inesistente")), res.stderr


def test_i3_file_fuori_repository(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    esterno = tmp_path / "esterno" / ".gitignore"
    _write_bytes(esterno, b"*.tmp\n")
    res = _run(repo, "--impronta", str(esterno))
    assert res.returncode != 0
    assert not any(_RIGA_IMPRONTA.match(r) for r in _righe_stdout(res)), "Nessuna impronta per file esterni"
    err = res.stderr.lower()
    assert any(k in err for k in ("fuori", "esterno")), res.stderr


def test_i3_cartella_non_ammessa(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "cartella").mkdir()
    res = _run(repo, "--impronta", "cartella")
    assert res.returncode != 0
    assert not any(_RIGA_IMPRONTA.match(r) for r in _righe_stdout(res))


# ---------------------------------------------------------------- I4


def test_i4_sola_lettura(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / "x.py", b"x = 1\r\n")
    _write_bytes(repo / "y.py", b"y = 2\n")
    assert _git(repo, "add", "y.py").returncode == 0
    prima = _stato_git(repo)
    bytes_prima = (repo / "x.py").read_bytes()
    res = _run(repo, "--impronta", "x.py", "y.py", "manca.py")
    assert res.returncode != 0
    assert _stato_git(repo) == prima, "--impronta non deve cambiare file, indice o stato Git"
    assert (repo / "x.py").read_bytes() == bytes_prima, "Il file non va riscritto (niente conversione fine riga)"


# ---------------------------------------------------------------- I5


def _moduli_locali_importati() -> list[Path]:
    albero = ast.parse(VERIFICA_RIC.read_text(encoding="utf-8"))
    nomi: set[str] = set()
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            nomi.update(a.name.split(".")[0] for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            nomi.add(nodo.module.split(".")[0])
    return sorted(p for n in nomi if (p := VERIFICA_RIC.parent / f"{n}.py").is_file())


def test_i5_limite_righe() -> None:
    def righe(p: Path) -> int:
        return len(p.read_text(encoding="utf-8").splitlines())

    assert righe(VERIFICA_RIC) <= 400, f"dev/verifica_ricevuta.py: {righe(VERIFICA_RIC)} righe > 400"
    for mod in _moduli_locali_importati():
        assert righe(mod) <= 400, f"{mod.name}: {righe(mod)} righe > 400"


def test_i5_moduli_estratti_sono_area_critica(tmp_path: Path) -> None:
    moduli = _moduli_locali_importati()
    if not moduli:
        pytest.skip("Nessun modulo locale estratto: vincolo non applicabile")
    repo = _repo(tmp_path)
    for mod in moduli:
        _write_bytes(repo / "dev" / mod.name, b"# modifica senza ricevuta\n")
    assert _git(repo, "add", "-A").returncode == 0
    res = _run(repo, "--staged")
    assert res.returncode != 0, "Modificare un modulo di verifica_ricevuta senza ricevuta deve essere bloccato"
    for mod in moduli:
        assert f"dev/{mod.name}" in (res.stdout + res.stderr), f"dev/{mod.name} deve risultare area critica"


# ---------------------------------------------------------------- I6


def test_i6_template_spiega_impronta() -> None:
    testo = TEMPLATE.read_text(encoding="utf-8")
    assert "--impronta" in testo, "Il modello di ricevuta deve indicare il comando --impronta"
    assert re.search(r"\bLF\b", testo), "Il modello deve dire che il calcolo e' normalizzato LF"


# ---------------------------------------------------------------- I7


def test_i7_tutti_segnala_differenza_solo_fine_riga(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    lf = b"alfa\nbeta\n"
    _write_bytes(repo / "solo_eol.txt", lf)
    _write_bytes(repo / "cambiato.txt", b"nuovo contenuto\n")
    crlf = lf.replace(b"\n", b"\r\n")
    vecchio = b"vecchio contenuto\n"
    righe = [f"{_sha16(crlf)}  solo_eol.txt", f"{_sha16(vecchio)}  cambiato.txt"]
    _write_bytes(repo / "docs" / "revisioni" / "ricevuta_y.md", _receipt("Prova I7", righe))
    _commit_all(repo)
    res = _run(repo, "--tutti")
    assert res.returncode != 0, "Resta un rifiuto (fail-closed)"
    uscita = (res.stdout + res.stderr).splitlines()
    riga_eol = [r for r in uscita if "solo_eol.txt" in r and "RIFIUTATO" in r]
    riga_mod = [r for r in uscita if "cambiato.txt" in r and "RIFIUTATO" in r]
    assert riga_eol and "fine riga" in riga_eol[0].lower(), f"Serve la nota 'fine riga': {riga_eol}"
    assert riga_mod and "fine riga" not in riga_mod[0].lower(), f"Nessuna nota per modifiche reali: {riga_mod}"


# ---------------------------------------------------------------- I8


def test_i8a_titolo_con_parola_impronte(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    contenuto = b"valore = 42\n"
    _write_bytes(repo / ".agents" / "guardia.py", contenuto)
    ricevuta = _receipt("Riallineamento impronte al formato LF", [f"{_sha16(contenuto)}  .agents/guardia.py"])
    _write_bytes(repo / "docs" / "revisioni" / "ricevuta_z.md", ricevuta)
    assert _git(repo, "add", "-A").returncode == 0
    res = _run(repo, "--staged")
    assert res.returncode == 0, "Titolo con 'impronte' non deve invalidare la ricevuta: " + res.stdout + res.stderr


def test_i8b_avviso_su_sezione_ignorata(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    contenuto = b"dato = 1\n"
    _write_bytes(repo / "modulo.py", contenuto)
    righe = ["# Da ricevuta_vecchia.md", f"{_sha16(contenuto)}  modulo.py"]
    _write_bytes(repo / "docs" / "revisioni" / "ricevuta_w.md", _receipt("Prova I8b", righe))
    _commit_all(repo)
    res = _run(repo, "--tutti")
    uscita = res.stdout + res.stderr
    avvisi = [r for r in uscita.splitlines() if "avviso" in r.lower()]
    assert avvisi, f"Serve un AVVISO per la sezione ignorata: {uscita}"
    assert any("ricevuta_w.md" in r and "Da ricevuta_vecchia.md" in r for r in avvisi), avvisi


def test_i8b_nessun_avviso_per_etichetta_del_repo_corrente(tmp_path: Path) -> None:
    repo = _repo(tmp_path, name="Archivio_Prova")
    contenuto = b"dato = 2\n"
    _write_bytes(repo / "modulo.py", contenuto)
    righe = ["# Archivio_Prova", f"{_sha16(contenuto)}  modulo.py"]
    _write_bytes(repo / "docs" / "revisioni" / "ricevuta_v.md", _receipt("Prova I8b bis", righe))
    _commit_all(repo)
    res = _run(repo, "--tutti")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "avviso" not in (res.stdout + res.stderr).lower(), "Etichetta del repository corrente: nessun avviso"
