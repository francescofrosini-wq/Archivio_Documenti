"""Verifica impronte SHA-256 dei lockfile e sincronizzazione esatta della .venv.

Uso:
  python dev/sincronizza_librerie.py --verifica-hash [--lock FILE ...]
      Controlla che ogni voce sia fissata con == e abbia solo --hash=sha256:<64 hex>.

  python dev/sincronizza_librerie.py [--lock FILE ...] [--python EXE] [--dry-run | --write]
      In --dry-run (default) segnala mancanti, versioni diverse ed extra senza toccare la .venv.
      In --write rimuove solo gli extra non protetti (mai pip/setuptools/wheel) e allinea i
      pacchetti mancanti o divergenti con pip install --require-hashes.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOCKS: tuple[Path, ...] = (
    PROJECT_ROOT / "requirements.lock.txt",
    PROJECT_ROOT / "dev" / "requirements-dev.lock.txt",
)
PROTECTED_PACKAGES: frozenset[str] = frozenset({"pip", "setuptools", "wheel"})

_PEP503_RE = re.compile(r"[-_.]+")
_PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?==([^\s\\]+)")
_ANY_HASH_RE = re.compile(r"--hash=(\S+)", re.IGNORECASE)
_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$", re.IGNORECASE)


@dataclass(frozen=True)
class LockEntry:
    name: str
    norm_name: str
    version: str
    hashes: tuple[str, ...]
    lineno: int
    source: Path


def normalize_pkg_name(name: str) -> str:
    """Normalizza nomi pacchetto Python secondo PEP 503."""
    return _PEP503_RE.sub("-", name.strip().lower()).strip("-")


def default_python_exe(root: Path = PROJECT_ROOT) -> Path:
    """Seleziona il Python della .venv di progetto se presente, altrimenti sys.executable."""
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python"):
        cand = root / rel
        if cand.is_file():
            return cand
    return Path(sys.executable)


def parse_lockfile(lock_path: Path) -> tuple[list[LockEntry], list[str]]:
    """Parsa e valida un lockfile pip con impronte SHA-256 (fail-closed)."""
    if not lock_path.exists():
        return [], [f"Lockfile mancante: {lock_path}"]
    if not lock_path.is_file():
        return [], [f"Lockfile non valido (non e' un file regolare): {lock_path}"]
    try:
        lines = lock_path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return [], [f"Impossibile leggere {lock_path}: {exc}"]

    logical: list[tuple[str, int]] = []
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
        logical.append((buf.strip(), start_no))
        buf = ""
    if buf.strip():
        logical.append((buf.strip(), start_no))

    if not logical:
        return [], [f"{lock_path.name}: nessuna voce trovata (lockfile vuoto)."]

    entries: list[LockEntry] = []
    errors: list[str] = []
    seen: dict[str, str] = {}
    for text, lineno in logical:
        pin = _PIN_RE.match(text)
        if not pin:
            errors.append(f"{lock_path.name}:{lineno} voce non fissata con '==': {text[:60]!r}")
            continue
        hashes = tuple(_ANY_HASH_RE.findall(text))
        if not hashes:
            errors.append(f"{lock_path.name}:{lineno} priva di '--hash=sha256:...': {text[:60]!r}")
            continue
        bad_hashes = [h for h in hashes if not _SHA256_RE.match(h)]
        if bad_hashes:
            errors.append(f"{lock_path.name}:{lineno} hash non valido (richiesto sha256 64 hex): {bad_hashes}")
            continue
        pkg_name = pin.group(1)
        version = pin.group(2)
        norm = normalize_pkg_name(pkg_name)
        if norm in seen and seen[norm] != version:
            errors.append(
                f"{lock_path.name}:{lineno} versione duplicata/incoerente per '{pkg_name}': "
                f"{seen[norm]} vs {version}"
            )
            continue
        seen[norm] = version
        entries.append(LockEntry(pkg_name, norm, version, hashes, lineno, lock_path))

    return entries, errors


def load_and_validate_locks(lock_paths: list[Path]) -> tuple[dict[str, LockEntry], list[LockEntry], list[str]]:
    """Carica piu' lockfile e rileva incoerenze o voci prive di SHA-256 valido."""
    desired: dict[str, LockEntry] = {}
    all_entries: list[LockEntry] = []
    errors: list[str] = []
    if not lock_paths:
        return {}, [], ["Nessun lockfile specificato."]
    for lock in lock_paths:
        entries, lock_errors = parse_lockfile(lock)
        errors.extend(lock_errors)
        for entry in entries:
            existing = desired.get(entry.norm_name)
            if existing is not None and existing.version != entry.version:
                errors.append(
                    f"Versione in conflitto tra {existing.source.name} e {entry.source.name} "
                    f"per '{entry.name}': {existing.version} vs {entry.version}"
                )
                continue
            desired[entry.norm_name] = entry
            all_entries.append(entry)
    return desired, all_entries, errors


def read_installed_packages(python_exe: Path) -> tuple[dict[str, tuple[str, str]], str]:
    """Legge i pacchetti installati tramite 'python -m pip list --format=json'."""
    if not python_exe.is_file():
        return {}, f"Interprete Python non trovato: {python_exe}"
    proc = subprocess.run(
        [str(python_exe), "-m", "pip", "list", "--format=json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return {}, f"Impossibile leggere i pacchetti installati con {python_exe}: {err}"
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {}, f"Output pip list non valido (JSON): {exc}"
    if not isinstance(data, list):
        return {}, "Output pip list inatteso (attesa una lista JSON)."

    installed: dict[str, tuple[str, str]] = {}
    for item in data:
        if not isinstance(item, dict) or "name" not in item or "version" not in item:
            continue
        name = str(item["name"])
        version = str(item["version"])
        installed[normalize_pkg_name(name)] = (name, version)
    return installed, ""


def compute_diff(
    desired: dict[str, LockEntry], installed: dict[str, tuple[str, str]]
) -> tuple[list[LockEntry], list[tuple[LockEntry, str]], list[str]]:
    """Calcola (mancanti, versioni_diverse, extra_non_protetti)."""
    missing: list[LockEntry] = []
    different: list[tuple[LockEntry, str]] = []
    for norm in sorted(desired):
        entry = desired[norm]
        cur = installed.get(norm)
        if cur is None:
            missing.append(entry)
        elif cur[1] != entry.version:
            different.append((entry, cur[1]))

    extras = [
        installed[norm][0]
        for norm in sorted(installed)
        if norm not in desired and norm not in PROTECTED_PACKAGES
    ]
    return missing, different, extras


def _locks_needing_install(
    lock_paths: list[Path],
    all_entries: list[LockEntry],
    needed_norms: set[str],
) -> list[Path]:
    """Ritorna i lockfile che contengono almeno un pacchetto mancante o con versione diversa."""
    needed_locks: set[Path] = {e.source for e in all_entries if e.norm_name in needed_norms}
    return [lp for lp in lock_paths if lp in needed_locks]


def _run_pip(python_exe: Path, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        [str(python_exe), "-m", "pip", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
        check=False,
    )
    out = (proc.stdout + "\n" + proc.stderr).strip()
    return int(proc.returncode), out


def sincronizza_librerie(
    lock_paths: list[Path],
    python_exe: Path,
    write: bool = False,
) -> int:
    """Confronta e (solo con --write) riallinea la .venv ai lockfile con hash verificati."""
    desired, all_entries, errors = load_and_validate_locks(lock_paths)
    if errors:
        print("[BLOCCO] Validazione lockfile fallita (nessuna modifica eseguita):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    installed, read_err = read_installed_packages(python_exe)
    if read_err:
        print(f"[BLOCCO] {read_err}", file=sys.stderr)
        return 1

    missing, different, extras = compute_diff(desired, installed)
    print(f"[INFO] Lockfile validati: {len(lock_paths)} ({len(desired)} pacchetti unici con hash SHA-256).")

    if missing:
        print("[MANCANTI] " + ", ".join(f"{e.name}=={e.version}" for e in missing))
    if different:
        print("[VERSIONE DIVERSA] " + ", ".join(f"{e.name} ({cur} -> {e.version})" for e, cur in different))
    if extras:
        print("[EXTRA] " + ", ".join(extras))
    if not (missing or different or extras):
        print("[OK] Ambiente .venv gia' allineato ai lockfile (zero mancanti, zero divergenti, zero extra).")
        return 0

    if not write:
        print("[SIMULAZIONE] Nessuna modifica eseguita in .venv. Usa --write per allineare.")
        return 0

    safe_extras = [pkg for pkg in extras if normalize_pkg_name(pkg) not in PROTECTED_PACKAGES]
    if safe_extras:
        rc, out = _run_pip(python_exe, ["uninstall", "-y", *safe_extras])
        if rc != 0:
            print(f"[ERRORE] Rimozione pacchetti extra fallita:\n{out}", file=sys.stderr)
            return 1
        print(f"[OK] Rimossi extra non protetti: {', '.join(safe_extras)}.")

    needed_norms = {e.norm_name for e in missing} | {e.norm_name for e, _ in different}
    for lock in _locks_needing_install(lock_paths, all_entries, needed_norms):
        rc, out = _run_pip(python_exe, ["install", "--require-hashes", "--no-deps", "-r", str(lock)])
        if rc != 0:
            print(f"[ERRORE] Installazione con --require-hashes da {lock.name} fallita:\n{out}", file=sys.stderr)
            return 1
        print(f"[OK] Allineate librerie da {lock.name} (--require-hashes).")

    print("[OK] Sincronizzazione librerie completata.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica hash SHA-256 dei lockfile e sincronizza la .venv (--dry-run di default)."
    )
    parser.add_argument(
        "--lock",
        dest="locks",
        action="append",
        type=Path,
        default=None,
        help="Percorso lockfile (ripetibile).",
    )
    parser.add_argument("--python", type=Path, default=None, help="Percorso interprete Python della .venv.")
    parser.add_argument("--verifica-hash", action="store_true", help="Verifica solo sintassi e hash SHA-256.")
    parser.add_argument("--dry-run", action="store_true", help="Simula senza modificare la .venv (default).")
    parser.add_argument("--write", action="store_true", help="Rimuove extra e installa con --require-hashes.")
    args = parser.parse_args(argv)

    if args.dry_run and args.write:
        print("[ERRORE] Non usare insieme --dry-run e --write.", file=sys.stderr)
        return 2
    if args.verifica_hash and args.write:
        print("[ERRORE] --verifica-hash e' di sola verifica: non usare con --write.", file=sys.stderr)
        return 2

    lock_paths = args.locks if args.locks else list(DEFAULT_LOCKS)
    if args.verifica_hash:
        desired, _, errors = load_and_validate_locks(lock_paths)
        if errors:
            print("[BLOCCO] Impronte SHA-256 non valide:", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        print(f"[OK] Lockfile validi: {len(lock_paths)} ({len(desired)} pacchetti con hash SHA-256 verificati).")
        return 0

    python_exe = args.python if args.python is not None else default_python_exe()
    return sincronizza_librerie(lock_paths, python_exe, write=bool(args.write))


if __name__ == "__main__":
    raise SystemExit(main())
