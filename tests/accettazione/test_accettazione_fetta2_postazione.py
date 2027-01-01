"""Test di accettazione del revisore esterno - Fetta 2 (Kit_Postazione essenziale: K3, K4, K5).

Autore: RUOLO REVISORE (chat separata, Gemini Helium XHigh), 2027-01-01.
Regola: chi sviluppa implementa finche' questi test sono verdi SENZA modificarli; se ritiene un test errato
si ferma e chiede all'utente.

Criteri d'ufficio approvati dall'utente (2027-01-01):
  K1/K2. Repo privato C:\\Sviluppo\\Kit_Postazione (origin/main) con soli file comuni e script di
         distribuzione --dry-run/--write con backup .bak e anti-downgrade: verificato su disco nella
         revisione finale (repo esterno, non testato da questa suite).
  K3. dev/sincronizza_regole.py (--sorgente, --dest, --dry-run default, --write):
      copia guidata GLOBAL_GEMINI.md -> ~/.gemini/GEMINI.md con anti-downgrade su Governance-Version,
      normalizzazione LF/BOM per SHA-256, rifiuto symlink su dest, backup .bak byte-esatto prima della
      scrittura atomica e verifica finale dell'hash LF.
  K4. dev/sincronizza_librerie.py (--lock ripetibile, --python, --dry-run default, --write, --verifica-hash)
      + impronte --hash=sha256:<64 hex> in requirements.lock.txt e dev/requirements-dev.lock.txt:
      rileva mancanti, versioni diverse ed extra senza toccare nulla in --dry-run; con --write rimuove solo
      gli extra non protetti (mai pip/setuptools/wheel), usa --require-hashes per installazioni e fallisce
      chiuso su lockfile assenti o privi di hash sha256 validi.
  K5. Modularita': nuovi file <= 400 righe; chiudi_sessione.bat non riscrive lockfile o regole.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import venv
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SYNC_REGOLE = PROJECT_ROOT / "dev" / "sincronizza_regole.py"
SYNC_LIBRERIE = PROJECT_ROOT / "dev" / "sincronizza_librerie.py"
APP_LOCK = PROJECT_ROOT / "requirements.lock.txt"
DEV_LOCK = PROJECT_ROOT / "dev" / "requirements-dev.lock.txt"
CHIUDI = PROJECT_ROOT / "dev" / "chiudi_sessione.bat"

_HASH_OK = "a" * 64
_HASH_OK_2 = "b" * 64
_ANY_HASH_RE = re.compile(r"--hash=(\S+)", re.IGNORECASE)
_PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?==([^\s\\]+)")


def _norm_lf(raw: bytes) -> bytes:
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _sha256_lf(path: Path) -> str:
    return hashlib.sha256(_norm_lf(path.read_bytes())).hexdigest()


def _gov_doc(version: str, body: str = "Regola di prova.\n") -> str:
    return f"# Regole Globali\n\n> **Governance-Version:** `{version}`\n\n{body}"


def _run_py(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    assert script.is_file(), f"Script mancante: {script}"
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


def _bak_files(dest: Path) -> list[Path]:
    return sorted(p for p in dest.parent.iterdir() if p.name.startswith(dest.name) and ".bak" in p.name.lower())


def _parse_pip_lock_entries(lock_path: Path) -> list[tuple[str, list[str], int]]:
    """Ritorna [(testo_riga_logica, [hash_flags], numero_riga_iniziale)]."""
    lines = lock_path.read_text(encoding="utf-8-sig").splitlines()
    entries: list[tuple[str, list[str], int]] = []
    buf = ""
    start_no = 0
    for lineno, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if not buf and (not stripped or stripped.startswith("#")):
            continue
        if not buf:
            start_no = lineno
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
            continue
        buf += stripped
        hashes = _ANY_HASH_RE.findall(buf)
        entries.append((buf.strip(), hashes, start_no))
        buf = ""
    if buf.strip():
        entries.append((buf.strip(), _ANY_HASH_RE.findall(buf), start_no))
    return entries


# --------------------------------------------------------------------------------------------------------------
# K3. Copia guidata regole globali (dev/sincronizza_regole.py)
# --------------------------------------------------------------------------------------------------------------

def test_K3a_dry_run_default_non_scrive_ne_crea_bak(tmp_path: Path):
    src = tmp_path / "src.md"
    dst = tmp_path / "dst.md"
    src.write_text(_gov_doc("2027-01-02.1", "Nuova regola.\n"), encoding="utf-8")
    old_bytes = _gov_doc("2027-01-01.5", "Vecchia regola.\n").encode("utf-8")
    dst.write_bytes(old_bytes)

    res = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst))
    assert res.returncode == 0, res.stdout + res.stderr
    assert dst.read_bytes() == old_bytes, "--dry-run (default) non deve modificare il file di destinazione."
    assert not _bak_files(dst), "--dry-run (default) non deve creare file .bak."


def test_K3b_write_copia_con_backup_bak_e_verifica_hash(tmp_path: Path):
    src = tmp_path / "src.md"
    dst = tmp_path / "dst.md"
    src.write_text(_gov_doc("2027-01-02.1", "Nuova regola.\n"), encoding="utf-8", newline="\n")
    old_bytes = _gov_doc("2027-01-01.5", "Vecchia regola.\n").replace("\n", "\r\n").encode("utf-8")
    dst.write_bytes(old_bytes)

    res = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst), "--write")
    assert res.returncode == 0, res.stdout + res.stderr
    baks = _bak_files(dst)
    assert baks, "--write deve creare un backup .bak prima di sovrascrivere."
    assert baks[0].read_bytes() == old_bytes, "Il backup .bak deve conservare i byte originali esatti."
    assert _sha256_lf(dst) == _sha256_lf(src), "Hash LF finale non corrisponde alla sorgente."


def test_K3c_write_gia_allineata_crlf_bom_non_crea_bak(tmp_path: Path):
    src = tmp_path / "src.md"
    dst = tmp_path / "dst.md"
    text = _gov_doc("2027-01-01.5", "Uguale.\n")
    src.write_bytes(text.encode("utf-8"))
    dst.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))

    res = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst), "--write")
    assert res.returncode == 0, res.stdout + res.stderr
    assert not _bak_files(dst), "Se gia' allineata (LF/BOM normalizzati) non va creato .bak."


def test_K3d_anti_downgrade_rifiuta_sovrascrittura(tmp_path: Path):
    src = tmp_path / "src.md"
    dst = tmp_path / "dst.md"
    src.write_text(_gov_doc("2027-01-01.5", "Vecchia.\n"), encoding="utf-8")
    newer_bytes = _gov_doc("2027-02-01.1", "Piu' recente.\n").encode("utf-8")
    dst.write_bytes(newer_bytes)

    res = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst), "--write")
    assert res.returncode != 0, "Anti-downgrade deve rifiutare di sovrascrivere una versione locale piu' recente."
    assert dst.read_bytes() == newer_bytes, "Il file piu' recente non deve essere alterato."
    assert not _bak_files(dst), "Su blocco anti-downgrade non va creato .bak."


@pytest.mark.parametrize("case", ["missing", "no_version", "bad_utf8"])
def test_K3e_rifiuta_sorgente_invalida(tmp_path: Path, case: str):
    src = tmp_path / "src.md"
    dst = tmp_path / "dst.md"
    orig = _gov_doc("2027-01-01.5", "Originale.\n").encode("utf-8")
    dst.write_bytes(orig)
    if case == "no_version":
        src.write_text("# Senza versione\nCorpo.\n", encoding="utf-8")
    elif case == "bad_utf8":
        src.write_bytes(b"\xff\xfe# rotto\n")

    res = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst), "--write")
    assert res.returncode != 0, f"Caso sorgente '{case}' doveva essere rifiutato."
    assert dst.read_bytes() == orig
    assert not _bak_files(dst)


@pytest.mark.parametrize("case", ["no_version", "bad_utf8"])
def test_K3f_rifiuta_destinazione_corrotta_o_senza_versione(tmp_path: Path, case: str):
    src = tmp_path / "src.md"
    dst = tmp_path / "dst.md"
    src.write_text(_gov_doc("2027-01-02.1", "Nuova.\n"), encoding="utf-8")
    bad = b"# Senza versione diversa\n" if case == "no_version" else b"\xff\xfe# dest rotta\n"
    dst.write_bytes(bad)

    res = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst), "--write")
    assert res.returncode != 0, f"Caso destinazione '{case}' doveva essere rifiutato (fail-closed)."
    assert dst.read_bytes() == bad
    assert not _bak_files(dst)


def test_K3g_rifiuta_destinazione_symlink(tmp_path: Path):
    src = tmp_path / "src.md"
    target = tmp_path / "target.md"
    link = tmp_path / "link.md"
    src.write_text(_gov_doc("2027-01-02.1", "Nuova.\n"), encoding="utf-8")
    orig = _gov_doc("2027-01-01.5", "Bersaglio.\n").encode("utf-8")
    target.write_bytes(orig)
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("Ambiente Windows senza permesso di creare symlink.")

    res = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(link), "--write")
    assert res.returncode != 0, "Deve rifiutare la scrittura su destinazione symlink."
    assert target.read_bytes() == orig


def test_K3h_crea_destinazione_se_mancante_solo_con_write(tmp_path: Path):
    src = tmp_path / "src.md"
    dst = tmp_path / "nuova" / "GEMINI.md"
    src.write_text(_gov_doc("2027-01-01.5", "Contenuto.\n"), encoding="utf-8")

    dry = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst))
    assert dry.returncode == 0, dry.stdout + dry.stderr
    assert not dst.exists(), "--dry-run non deve creare file mancanti."

    wrt = _run_py(SYNC_REGOLE, "--sorgente", str(src), "--dest", str(dst), "--write")
    assert wrt.returncode == 0, wrt.stdout + wrt.stderr
    assert dst.is_file() and _sha256_lf(dst) == _sha256_lf(src)


# --------------------------------------------------------------------------------------------------------------
# K4. Lockfile con impronte SHA-256 + sincronizzazione librerie .venv
# --------------------------------------------------------------------------------------------------------------

def _build_fake_venv(tmp_path: Path, installed: dict[str, str]) -> tuple[Path, Path]:
    """Crea una .venv isolata senza pip reale; pip finto registra ogni comando in calls.jsonl."""
    vdir = tmp_path / "fake_venv"
    venv.EnvBuilder(with_pip=False, system_site_packages=False).create(vdir)
    site_dir = vdir / ("Lib" if os.name == "nt" else f"lib/python{sys.version_info.major}.{sys.version_info.minor}") / "site-packages"
    site_dir.mkdir(parents=True, exist_ok=True)
    log_file = tmp_path / "pip_calls.jsonl"

    for name, ver in installed.items():
        dist_dir = site_dir / f"{name.replace('-', '_')}-{ver}.dist-info"
        dist_dir.mkdir(parents=True, exist_ok=True)
        (dist_dir / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {ver}\n", encoding="utf-8")

    pip_pkg = site_dir / "pip"
    pip_pkg.mkdir(parents=True, exist_ok=True)
    (pip_pkg / "__init__.py").write_text("", encoding="utf-8")
    (pip_pkg / "__main__.py").write_text(
        "import json, pathlib, sys\n"
        f"LOG = pathlib.Path({str(log_file)!r})\n"
        f"INSTALLED = {json.dumps(installed)!r}\n"
        "args = sys.argv[1:]\n"
        "with LOG.open('a', encoding='utf-8') as fh:\n"
        "    fh.write(json.dumps(args) + '\\n')\n"
        "if 'list' in args:\n"
        "    data = [{'name': k, 'version': v} for k, v in json.loads(INSTALLED).items()]\n"
        "    print(json.dumps(data))\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )
    py_exe = vdir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return py_exe, log_file


def _read_pip_calls(log_file: Path) -> list[list[str]]:
    if not log_file.is_file():
        return []
    return [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_K4a_lockfile_reali_hanno_hash_sha256_validi():
    for lock in (APP_LOCK, DEV_LOCK):
        assert lock.is_file(), f"Lockfile mancante: {lock}"
        entries = _parse_pip_lock_entries(lock)
        assert entries, f"{lock.name}: nessuna voce trovata."
        problems: list[str] = []
        for text, hashes, lineno in entries:
            if not _PIN_RE.match(text):
                problems.append(f"{lock.name}:{lineno} non fissata con ==: {text[:60]!r}")
                continue
            if not hashes:
                problems.append(f"{lock.name}:{lineno} priva di --hash=sha256: {text[:60]!r}")
                continue
            bad = [h for h in hashes if not re.match(r"^sha256:[0-9a-f]{64}$", h, re.IGNORECASE)]
            if bad:
                problems.append(f"{lock.name}:{lineno} hash non valido: {bad}")
        assert not problems, "Lockfile senza impronte SHA-256 valide:\n" + "\n".join(problems[:15])


@pytest.mark.parametrize(
    ("name", "content", "expect_ok"),
    [
        ("valido", f"pkg-a==1.0.0 \\\n    --hash=sha256:{_HASH_OK} \\\n    --hash=sha256:{_HASH_OK_2}\n", True),
        ("senza_hash", "pkg-a==1.0.0\n", False),
        ("hash_corto", "pkg-a==1.0.0 --hash=sha256:1234abcd\n", False),
        ("algoritmo_md5", f"pkg-a==1.0.0 --hash=md5:{'a' * 32}\n", False),
        ("non_pinnato", f"pkg-a>=1.0.0 --hash=sha256:{_HASH_OK}\n", False),
    ],
)
def test_K4b_verifica_hash_lockfile(tmp_path: Path, name: str, content: str, expect_ok: bool):
    lock = tmp_path / f"{name}.lock.txt"
    lock.write_text(content, encoding="utf-8")
    res = _run_py(SYNC_LIBRERIE, "--verifica-hash", "--lock", str(lock))
    if expect_ok:
        assert res.returncode == 0, res.stdout + res.stderr
    else:
        assert res.returncode != 0, f"Caso '{name}' doveva essere rifiutato."


def test_K4b_verifica_hash_rifiuta_lock_mancante(tmp_path: Path):
    res = _run_py(SYNC_LIBRERIE, "--verifica-hash", "--lock", str(tmp_path / "assente.lock.txt"))
    assert res.returncode != 0


def test_K4c_dry_run_segnala_extra_mancanti_e_divergenti_senza_rimuovere(tmp_path: Path):
    lock = tmp_path / "req.lock.txt"
    lock.write_text(
        f"pkg-ok==1.0.0 --hash=sha256:{_HASH_OK}\n"
        f"pkg-miss==2.0.0 --hash=sha256:{_HASH_OK}\n"
        f"pkg-diff==3.0.0 --hash=sha256:{_HASH_OK}\n",
        encoding="utf-8",
    )
    py_exe, log_file = _build_fake_venv(
        tmp_path,
        {"pkg-ok": "1.0.0", "pkg-diff": "2.9.0", "pacchetto-extra": "0.1.0", "pip": "26.3.1"},
    )
    res = _run_py(SYNC_LIBRERIE, "--lock", str(lock), "--python", str(py_exe))
    out = (res.stdout + res.stderr).lower()
    assert "pacchetto-extra" in out, f"Deve segnalare pacchetto extra: {out!r}"
    assert "pkg-miss" in out, f"Deve segnalare pacchetto mancante: {out!r}"
    assert "pkg-diff" in out, f"Deve segnalare versione diversa: {out!r}"
    calls = _read_pip_calls(log_file)
    assert not any("uninstall" in c or "install" in c for c in calls), (
        f"--dry-run (default) non deve eseguire pip install/uninstall: {calls}"
    )


def test_K4d_write_rimuove_extra_protegge_pip_e_usa_require_hashes(tmp_path: Path):
    lock = tmp_path / "req.lock.txt"
    lock.write_text(
        f"pkg-ok==1.0.0 --hash=sha256:{_HASH_OK}\n"
        f"pkg-miss==2.0.0 --hash=sha256:{_HASH_OK}\n",
        encoding="utf-8",
    )
    py_exe, log_file = _build_fake_venv(
        tmp_path,
        {"pkg-ok": "1.0.0", "pacchetto-extra": "0.1.0", "pip": "26.3.1", "setuptools": "75.0.0", "wheel": "0.45.0"},
    )
    res = _run_py(SYNC_LIBRERIE, "--lock", str(lock), "--python", str(py_exe), "--write")
    assert res.returncode == 0, res.stdout + res.stderr
    calls = _read_pip_calls(log_file)
    uninstall_calls = [c for c in calls if "uninstall" in c]
    install_calls = [c for c in calls if "install" in c]
    assert uninstall_calls, f"--write deve disinstallare pacchetto-extra. Chiamate: {calls}"
    uninst_flat = " ".join(tok.lower() for c in uninstall_calls for tok in c)
    assert "pacchetto-extra" in uninst_flat
    uninst_args = " ".join(tok for c in uninstall_calls for tok in c[c.index("uninstall") + 1 :]).lower()
    for protected in ("pip", "setuptools", "wheel"):
        assert not re.search(rf"(?<![\w-]){protected}(?![\w-])", uninst_args), (
            f"Pacchetto protetto '{protected}' non deve mai essere rimosso: {uninstall_calls}"
        )
    assert install_calls, f"--write deve installare pkg-miss con --require-hashes. Chiamate: {calls}"
    assert all("--require-hashes" in c for c in install_calls), (
        f"Ogni pip install deve includere '--require-hashes': {install_calls}"
    )


def test_K4e_write_fail_closed_su_lock_senza_hash(tmp_path: Path):
    lock = tmp_path / "req_nohash.lock.txt"
    lock.write_text("pkg-ok==1.0.0\n", encoding="utf-8")
    py_exe, log_file = _build_fake_venv(tmp_path, {"pkg-ok": "1.0.0", "pacchetto-extra": "0.1.0", "pip": "26.3.1"})
    res = _run_py(SYNC_LIBRERIE, "--lock", str(lock), "--python", str(py_exe), "--write")
    assert res.returncode != 0, "--write deve rifiutare un lockfile senza hash sha256."
    calls = _read_pip_calls(log_file)
    assert not any("uninstall" in c or "install" in c for c in calls), (
        f"Su lockfile senza hash non deve partire nessuna modifica pip: {calls}"
    )


def test_K4f_chiudi_sessione_non_riscrive_lockfile_o_regole():
    offending: list[str] = []
    for lineno, line in enumerate(CHIUDI.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        s = line.strip()
        if not s or s.upper().startswith("REM") or s.startswith("::") or s.lower().startswith("echo"):
            continue
        if any(tok in s for tok in ("--aggiorna-lock", "sincronizza_librerie", "sincronizza_regole", "--write")):
            offending.append(f"riga {lineno}: {s}")
    assert not offending, f"chiudi_sessione.bat non deve riscrivere lockfile o regole: {offending}"


# --------------------------------------------------------------------------------------------------------------
# K5. Soglia righe nuovi moduli
# --------------------------------------------------------------------------------------------------------------

def test_K5a_nuovi_moduli_sotto_400_righe():
    for script in (SYNC_REGOLE, SYNC_LIBRERIE):
        assert script.is_file(), f"Modulo mancante: {script}"
        count = len(script.read_text(encoding="utf-8").splitlines())
        assert count <= 400, f"{script.name} supera 400 righe ({count})."
