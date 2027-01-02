"""Test di accettazione del revisore esterno — hardening lettore ricevute (criteri H1-H6).

Autore: RUOLO REVISORE (secondo parere indipendente, Gemini Helium XHigh), 2027-01-02.
Regola: chi sviluppa corregge il codice finche' questi test sono verdi SENZA modificarli.
Se un test sembra sbagliato ci si ferma e si chiede all'utente (GLOBAL_GEMINI.md par. 3).

Criteri d'ufficio H1-H6 (chiusura buchi trovati sul commit c33cf8c):
  H1. Esito univoco e fuori dai blocchi di codice: righe `- **Esito:**` dentro ```/~~~ vengono ignorate;
      se compaiono piu' righe `- **Esito:**` con stati discordanti, prevale fail-closed (mai VERDE).
  H2. Lettura rigorosa dell'Esito: confini di parola (`\\bverde\\b`, `\\brosso\\b`, `\\bsospesa\\b`),
      niente rimozione cieca delle parentesi (es. `(SOSPESA)` o `(NON VERDE)` non devono sparire);
      stati bloccanti (`SOSPESA`, `ROSSO`, `non verde`, negazioni prima di `verde`) vincono su `VERDE`.
      Resta valido il testo barrato `~~...~~` per superare un vecchio stato (es. `~~VERDE~~ -> SOSPESA`).
  H3. `Sostituisce:` sicuro: ignorare blocchi di codice, testo barrato, backtick di esempio e frasi
      negative (`non  sostituisce`, `non la sostituisce`). Rifiutare cicli reciproci `A <-> B`
      (fail-closed, uscita != 0) e propagare transitivamente `A -> B -> C` solo attraverso ricevute
      `VERDE`/`SOSPESA` (regola unica Kit_Postazione 564a9e5; una `ROSSO` non propaga la sospensione).
  H4. Blocco impronte pulito: una riga `#` vuota seguita da impronte viene rifiutata (uscita != 0);
      un'etichetta `#` di altro repository produce `[AVVISO]` anche in `--staged`;
      righe duplicate per lo stesso file con impronte diverse vengono rifiutate (uscita != 0).
  H5. Titolo livello 1 vs sezione `# Impronte`: il titolo `# ... impronte ...` resta innocuo (I8a),
      ma una sezione `# ... impronte ...` seguita da blocco ``` con impronte non viene mai ignorata
      in silenzio (uscita != 0 se contiene un'impronta errata).
  H6. Robustezza modulo: `python -m dev.verifica_ricevuta --tutti` funziona; se manca
      `dev/verifica_ricevuta_parser.py` lo script esce con codice != 0 e messaggio chiaro in italiano
      (senza traceback Python grezzo).
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
VERIFICA_RIC = PROJECT_ROOT / "dev" / "verifica_ricevuta.py"
GIT = shutil.which("git")
_GIT_ID = ["-c", "user.name=Revisore", "-c", "user.email=revisore@example.invalid", "-c", "commit.gpgsign=false"]

pytestmark = pytest.mark.skipif(GIT is None, reason="git non disponibile")


def _sha16(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()[:16]


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [GIT, *_GIT_ID, *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _commit_all(repo: Path, msg: str = "base") -> None:
    assert _git(repo, "add", "-A").returncode == 0
    res = _git(repo, "commit", "-q", "-m", msg)
    assert res.returncode == 0, res.stdout + res.stderr


def _repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    assert _git(repo, "init", "-q").returncode == 0
    assert _git(repo, "checkout", "-q", "-b", "feat/hardening").returncode == 0
    assert _git(repo, "config", "core.autocrlf", "false").returncode == 0
    _write_bytes(repo / "LEGGIMI.txt", b"base\n")
    _commit_all(repo)
    return repo


def _run(cwd: Path, *args: str, script: Path = VERIFICA_RIC) -> subprocess.CompletedProcess:
    assert script.is_file(), f"Manca {script}"
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _receipt(hdr: list[str], righe_impronte: list[str], heading: str = "## 4. Impronte dei file revisionati") -> bytes:
    testo = "\n".join([*hdr, "", heading, "```text", *righe_impronte, "```", ""])
    return testo.encode("utf-8")


# ---------------------------------------------------------------- H1: Esito multiplo e fence


def test_h1_esito_rosso_poi_verde_non_sblocca_commit(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    contenuto = b"crit = 1\n"
    _write_bytes(repo / ".agents" / "guardia.py", contenuto)
    ric = _receipt(
        ["# Ricevuta H1a", "- **Esito:** 🔴 **ROSSO**", "", "## Note", "- **Esito:** 🟢 **VERDE**"],
        [f"{_sha16(contenuto)}  .agents/guardia.py"],
    )
    _write_bytes(repo / "docs" / "revisioni" / "r_h1a.md", ric)
    assert _git(repo, "add", "-A").returncode == 0
    res = _run(repo, "--staged")
    assert res.returncode != 0, "ROSSO seguito da VERDE non deve mai risultare VERDE: " + res.stdout + res.stderr


def test_h1_esito_verde_in_blocco_codice_viene_ignorato(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    contenuto = b"crit = 2\n"
    _write_bytes(repo / ".agents" / "guardia.py", contenuto)
    ric = _receipt(
        ["# Ricevuta H1b", "- **Esito:** **SOSPESA**", "", "```markdown", "- **Esito:** 🟢 **VERDE**", "```"],
        [f"{_sha16(contenuto)}  .agents/guardia.py"],
    )
    _write_bytes(repo / "docs" / "revisioni" / "r_h1b.md", ric)
    assert _git(repo, "add", "-A").returncode == 0
    res = _run(repo, "--staged")
    assert res.returncode != 0, "Esempio dentro blocco codice non deve promuovere SOSPESA a VERDE: " + res.stdout + res.stderr


# ---------------------------------------------------------------- H2: Esito rigoroso


@pytest.mark.parametrize(
    "esito_raw",
    [
        "VERDETTO: 🔴 ROSSO",
        "Non ancora verde",
        "NON è **VERDE**",
        "🔴 **ROSSO** su auth, 🟢 **VERDE** su UI",
        "🟢 **VERDE** (SOSPESA)",
        "🟢 **VERDE** (NON VERDE)",
        "🟢 **VERDE** *(esito reale: NON VERDE)*",
        "🟢 **VERDE** (note (annidate) SOSPESA)",
        "~~🟢 VERDE~~ 🔴 **ROSSO**",
    ],
)
def test_h2_esito_ambiguo_o_negato_non_sblocca_commit(tmp_path: Path, esito_raw: str) -> None:
    repo = _repo(tmp_path)
    contenuto = b"crit = 3\n"
    _write_bytes(repo / ".agents" / "guardia.py", contenuto)
    ric = _receipt(["# Ricevuta H2", f"- **Esito:** {esito_raw}"], [f"{_sha16(contenuto)}  .agents/guardia.py"])
    _write_bytes(repo / "docs" / "revisioni" / "r_h2.md", ric)
    assert _git(repo, "add", "-A").returncode == 0
    res = _run(repo, "--staged")
    assert res.returncode != 0, f"Esito {esito_raw!r} non deve essere trattato come VERDE: {res.stdout}{res.stderr}"


def test_h2_testo_barrato_sostituisce_vecchio_stato(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    contenuto = b"crit = 4\n"
    _write_bytes(repo / ".agents" / "guardia.py", contenuto)
    _write_bytes(
        repo / "docs" / "revisioni" / "r_sosp.md",
        _receipt(["# Sospesa", "- **Esito:** ~~🟢 **VERDE**~~ → **SOSPESA**"], [f"{_sha16(contenuto)}  .agents/guardia.py"]),
    )
    assert _git(repo, "add", "-A").returncode == 0
    assert _run(repo, "--staged").returncode != 0, "Una ricevuta barrata verso SOSPESA non deve valere come VERDE"


# ---------------------------------------------------------------- H3: Sostituisce sicuro


@pytest.mark.parametrize(
    "righe_extra",
    [
        ["- **Esito:** 🟢 **VERDE** (~~sostituisce r_orig.md~~)"],
        ["- **Esito:** 🟢 **VERDE** (non  sostituisce r_orig.md)"],
        ["- **Esito:** 🟢 **VERDE** (non la sostituisce r_orig.md)"],
        ["- **Esito:** 🟢 **VERDE**", "```text", "- **Sostituisce:** r_orig.md", "```"],
        ["- **Esito:** 🟢 **VERDE**", "- **Sostituisce:** nessuna (es. `r_orig.md` resta attiva)"],
    ],
)
def test_h3_citazioni_o_negazioni_non_disattivano_ricevuta_attiva(tmp_path: Path, righe_extra: list[str]) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / ".agents" / "g.py", b"reale\n")
    _write_bytes(
        repo / "docs" / "revisioni" / "r_orig.md",
        _receipt(["# Orig", "- **Esito:** 🟢 **VERDE**"], [f"{_sha16(b'SBAGLIATO')}  .agents/g.py"]),
    )
    _write_bytes(
        repo / "docs" / "revisioni" / "r_new.md",
        _receipt(["# New", *righe_extra], [f"{_sha16(b'base\n')}  LEGGIMI.txt"]),
    )
    _commit_all(repo)
    res = _run(repo, "--tutti")
    out = res.stdout + res.stderr
    assert res.returncode != 0 and "r_orig.md" in out and "impronta divergente" in out.lower(), (
        f"r_orig.md non doveva essere disattivata da {righe_extra!r}: {out}"
    )


def test_h3_sostituzione_reciproca_rifiutata(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / ".agents" / "g.py", b"reale\n")
    _write_bytes(
        repo / "docs" / "revisioni" / "r_a.md",
        _receipt(["# A", "- **Sostituisce:** r_b.md", "- **Esito:** 🟢 **VERDE**"], [f"{_sha16(b'SBAGLIATO')}  .agents/g.py"]),
    )
    _write_bytes(
        repo / "docs" / "revisioni" / "r_b.md",
        _receipt(["# B", "- **Sostituisce:** r_a.md", "- **Esito:** 🟢 **VERDE**"], [f"{_sha16(b'base\n')}  LEGGIMI.txt"]),
    )
    _commit_all(repo)
    res = _run(repo, "--tutti")
    out = res.stdout + res.stderr
    assert res.returncode != 0 and "ciclo" in out.lower(), "Ciclo reciproco A <-> B non rifiutato come ciclo: " + out


def test_h3_propagazione_transitiva_sostituzioni(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / ".agents" / "g.py", b"reale\n")
    _write_bytes(
        repo / "docs" / "revisioni" / "r_c.md",
        _receipt(["# C", "- **Esito:** 🟢 **VERDE**"], [f"{_sha16(b'SBAGLIATO')}  .agents/g.py"]),
    )
    _write_bytes(
        repo / "docs" / "revisioni" / "r_b.md",
        _receipt(["# B", "- **Sostituisce:** r_c.md", "- **Esito:** 🟢 **VERDE**"], [f"{_sha16(b'base\n')}  LEGGIMI.txt"]),
    )
    _write_bytes(
        repo / "docs" / "revisioni" / "r_a.md",
        _receipt(["# A", "- **Sostituisce:** r_b.md", "- **Esito:** 🟢 **VERDE**"], [f"{_sha16(b'base\n')}  LEGGIMI.txt"]),
    )
    _commit_all(repo)
    res = _run(repo, "--tutti")
    out = res.stdout + res.stderr
    assert res.returncode == 0 and "Ricevute attive: 1" in out and "Ricevute totali: 3" in out, (
        f"Catena VERDE A -> B -> C deve sospendere B e C lasciando solo A attiva: {out}"
    )

    _write_bytes(
        repo / "docs" / "revisioni" / "r_b.md",
        _receipt(["# B", "- **Sostituisce:** r_c.md", "- **Esito:** 🔴 **ROSSO**"], [f"{_sha16(b'base\n')}  LEGGIMI.txt"]),
    )
    _commit_all(repo, msg="b rossa")
    res_rosso = _run(repo, "--tutti")
    out_rosso = res_rosso.stdout + res_rosso.stderr
    assert res_rosso.returncode != 0 and "r_c.md" in out_rosso and "impronta divergente" in out_rosso.lower(), (
        f"Una ricevuta B ROSSO non deve propagare la sospensione a C: {out_rosso}"
    )


# ---------------------------------------------------------------- H4: Etichette # e duplicati


def test_h4_cancelletto_vuoto_non_scarta_impronte(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / "a.py", b"val = 1\n")
    _write_bytes(
        repo / "docs" / "revisioni" / "r_hash.md",
        _receipt(["# H4a", "- **Esito:** 🟢 **VERDE**"], ["#", f"{_sha16(b'SBAGLIATO')}  a.py"]),
    )
    _commit_all(repo)
    res = _run(repo, "--tutti")
    assert res.returncode != 0, "Una riga '#' vuota non deve nascondere impronte errate: " + res.stdout + res.stderr


def test_h4_avviso_etichetta_ignorata_anche_in_staged(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / "a.py", b"val = 1\n")
    _write_bytes(
        repo / "docs" / "revisioni" / "r_lbl.md",
        _receipt(["# H4b", "- **Esito:** 🟢 **VERDE**"], ["# Backend", f"{_sha16(b'SBAGLIATO')}  a.py"]),
    )
    assert _git(repo, "add", "-A").returncode == 0
    res = _run(repo, "--staged")
    uscita = res.stdout + res.stderr
    assert "avviso" in uscita.lower() and "Backend" in uscita and "r_lbl.md" in uscita, (
        f"Serve AVVISO con nome ricevuta ed etichetta anche in --staged: {uscita!r}"
    )


def test_h4_impronte_duplicate_discordanti_rifiutate(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    contenuto = b"val = 2\n"
    _write_bytes(repo / "a.py", contenuto)
    _write_bytes(
        repo / "docs" / "revisioni" / "r_dup.md",
        _receipt(
            ["# H4c", "- **Esito:** 🟢 **VERDE**"],
            [f"{_sha16(b'SBAGLIATO')}  a.py", f"{_sha16(contenuto)}  a.py"],
        ),
    )
    _commit_all(repo)
    res = _run(repo, "--tutti")
    assert res.returncode != 0, "Due impronte diverse per lo stesso file devono essere rifiutate: " + res.stdout + res.stderr


# ---------------------------------------------------------------- H5: Sezione H1 Impronte


def test_h5_sezione_livello_1_impronte_non_ignorata_in_silenzio(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_bytes(repo / ".agents" / "a.py", b"reale = 1\n")
    _write_bytes(
        repo / "docs" / "revisioni" / "r_h5.md",
        _receipt(
            ["# Ricevuta impronte", "- **Esito:** 🟢 **VERDE**"],
            [f"{_sha16(b'SBAGLIATO')}  .agents/a.py"],
            heading="# 4. Impronte dei file",
        ),
    )
    _commit_all(repo)
    res = _run(repo, "--tutti")
    assert res.returncode != 0, "Una sezione '# 4. Impronte dei file' con hash errato non va ignorata: " + res.stdout + res.stderr


# ---------------------------------------------------------------- H6: Robustezza modulo


def test_h6_esecuzione_come_modulo_python(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    res = subprocess.run(
        [sys.executable, "-m", "dev.verifica_ricevuta", "--tutti", "--root", str(repo)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert res.returncode == 0, f"python -m dev.verifica_ricevuta deve funzionare: {res.stdout}{res.stderr}"


def test_h6_modulo_mancante_messaggio_chiaro_italiano(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    copia = tmp_path / "isolato"
    copia.mkdir()
    script = copia / "verifica_ricevuta.py"
    shutil.copy2(VERIFICA_RIC, script)
    res = _run(repo, "--tutti", "--root", str(repo), script=script)
    err = res.stderr.lower()
    assert res.returncode != 0
    assert "traceback" not in err, f"Atteso messaggio italiano chiaro, non traceback grezzo: {res.stderr!r}"
    assert "verifica_ricevuta_parser" in err and any(k in err for k in ("mancante", "manca", "non trovato")), res.stderr
