"""Test ratchet portabile sulle dimensioni dei file e sui suffissi duplicati (_2/_partN).

Verifica automatica (identica in tutti i progetti):
- scansiona tutto il progetto dalla radice (.py, .js, .mjs, .css, .html, .bat, .ps1),
  saltando le sole cartelle tecniche fisse;
- legge excluded_files ed excluded_dirs da tests/file_size_baseline.json (mai dal codice);
- fallisce con messaggio in italiano da ufficio se trova 0 file di codice;
- vieta nuovi file oltre 400 righe (600 in tests/), crescita oltre baseline e suffissi _2/_partN;
- via CLI (--write) consente SOLO creazione iniziale o abbassamento/rimozione.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = PROJECT_ROOT / "tests" / "file_size_baseline.json"
CODE_EXTENSIONS = frozenset({".py", ".js", ".mjs", ".css", ".html", ".bat", ".ps1"})
SKIP_DIR_NAMES = frozenset({
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".pytest_cache", ".ruff_cache", "dist", "build", "output",
})
DEFAULT_LIMIT, TESTS_LIMIT = 400, 600
FORBIDDEN_SUFFIX_RE = re.compile(r"(_2|_part\d+)$", re.IGNORECASE)


def _norm_rel(value: str) -> str:
    return value.replace("\\", "/").strip("/")


def limit_for_relpath(rel_path: str) -> int:
    return TESTS_LIMIT if rel_path.startswith("tests/") else DEFAULT_LIMIT


def count_lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def scan_repository(
    root: Path = PROJECT_ROOT,
    excluded_files: Iterable[str] = (),
    excluded_dirs: Iterable[str] = (),
) -> tuple[dict[str, int], dict[str, int], list[str]]:
    """Restituisce (tutti_i_file, file_oltre_soglia, file_con_nome_vietato)."""
    excl_files = {_norm_rel(f) for f in excluded_files if _norm_rel(f)}
    excl_dirs = tuple(_norm_rel(d) for d in excluded_dirs if _norm_rel(d))
    all_counts, over_threshold, bad_names = {}, {}, []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part.lower() in SKIP_DIR_NAMES for part in rel.parts[:-1]):
            continue
        rel_path = rel.as_posix()
        if rel_path in excl_files or any(rel_path.startswith(p + "/") for p in excl_dirs):
            continue
        if path.suffix.lower() not in CODE_EXTENSIONS:
            continue
        if FORBIDDEN_SUFFIX_RE.search(path.stem):
            bad_names.append(rel_path)
        lines = count_lines(path)
        all_counts[rel_path] = lines
        if lines > limit_for_relpath(rel_path):
            over_threshold[rel_path] = lines
    return all_counts, over_threshold, bad_names


def _read_str_list(data: dict[str, object], key: str) -> list[str]:
    raw = data.get(key, [])
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise ValueError(f"Elenco di riferimento non valido: '{key}' deve essere una lista di testi.")
    return [_norm_rel(item) for item in raw if _norm_rel(item)]


def load_baseline_data(baseline_path: Path = BASELINE_PATH) -> tuple[dict[str, int], list[str], list[str]]:
    """Carica (files, excluded_files, excluded_dirs) dalla baseline JSON."""
    if not baseline_path.exists():
        raise FileNotFoundError(
            f"Elenco di riferimento mancante ({baseline_path}). "
            "Crearlo prima con: python tests/test_file_size_ratchet.py --write"
        )
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise ValueError(f"Elenco di riferimento non valido ({baseline_path}): manca la sezione 'files'.")
    files: dict[str, int] = {}
    for key, value in data["files"].items():
        if not isinstance(key, str) or not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"Voce non valida nell'elenco di riferimento: {key!r} -> {value!r}.")
        files[_norm_rel(key)] = value
    return files, _read_str_list(data, "excluded_files"), _read_str_list(data, "excluded_dirs")


def load_baseline(baseline_path: Path = BASELINE_PATH) -> dict[str, int]:
    return load_baseline_data(baseline_path)[0]


def check_non_empty(all_counts: dict[str, int]) -> list[str]:
    if not all_counts:
        return [
            "Nessun file di codice trovato nel progetto: controlla la cartella di avvio "
            "o le esclusioni in tests/file_size_baseline.json."
        ]
    return []


def find_size_violations(all_counts: dict[str, int], baseline: dict[str, int]) -> list[str]:
    """Segnala nuovi file oltre soglia e file di riferimento cresciuti."""
    errors: list[str] = []
    for rel_path, current in sorted(all_counts.items()):
        limit = limit_for_relpath(rel_path)
        if rel_path in baseline:
            allowed = baseline[rel_path]
            if current > allowed:
                errors.append(
                    f"File cresciuto oltre il limite storico: {rel_path} "
                    f"({current} righe invece di al massimo {allowed}, +{current - allowed} righe). "
                    "Prima di aggiungere altra logica, estrai un modulo riutilizzabile. "
                    "Alzare il limite richiede il parere del revisore COM-21."
                )
        elif current > limit:
            errors.append(
                f"Nuovo file troppo lungo: {rel_path} "
                f"({current} righe, limite massimo {limit}, +{current - limit} righe). "
                "Dividi la logica in moduli piu' piccoli prima di chiudere il blocco."
            )
    return errors


def find_name_violations(bad_names: list[str]) -> list[str]:
    return [
        f"Nome file non ammesso (suffisso duplicato tipo _2 o _part2): {rel_path}. "
        "Usa un nome chiaro che descriva la funzione del modulo."
        for rel_path in sorted(bad_names)
    ]


def build_baseline_payload(
    files: dict[str, int], excluded_files: Iterable[str] = (), excluded_dirs: Iterable[str] = ()
) -> dict[str, object]:
    return {
        "default_limit": DEFAULT_LIMIT,
        "tests_limit": TESTS_LIMIT,
        "excluded_dirs": sorted({_norm_rel(d) for d in excluded_dirs if _norm_rel(d)}),
        "excluded_files": sorted({_norm_rel(f) for f in excluded_files if _norm_rel(f)}),
        "files": dict(sorted(files.items())),
    }


def plan_baseline_update(
    over_threshold: dict[str, int], existing: dict[str, int] | None
) -> tuple[dict[str, int], list[str], list[str]]:
    """Restituisce (nuovi_valori, rifiuti, modifiche_in_calo)."""
    if existing is None:
        return dict(sorted(over_threshold.items())), [], []
    refusals, decreases, updated = [], [], {}
    for rel_path, current in sorted(over_threshold.items()):
        if rel_path not in existing:
            refusals.append(
                f"Rifiutato: impossibile aggiungere il nuovo file '{rel_path}' ({current} righe) "
                "alla baseline esistente. Riducilo entro la soglia oppure chiedi prima il parere "
                "del revisore COM-21."
            )
            continue
        allowed = existing[rel_path]
        if current > allowed:
            refusals.append(
                f"Rifiutato: impossibile alzare il limite di '{rel_path}' "
                f"da {allowed} a {current} righe (+{current - allowed}). "
                "Alzare la baseline richiede il parere del revisore COM-21, "
                "non l'aggiornamento automatico."
            )
            continue
        updated[rel_path] = current
        if current < allowed:
            decreases.append(f"Ridotto: {rel_path} ({allowed} -> {current} righe)")
    for rel_path, allowed in sorted(existing.items()):
        if rel_path not in over_threshold:
            decreases.append(f"Rimosso (ora entro soglia o eliminato): {rel_path} (era {allowed} righe)")
    return updated, refusals, decreases


def _save_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_baseline(
    root: Path = PROJECT_ROOT, baseline_path: Path = BASELINE_PATH, dry_run: bool = True
) -> tuple[int, list[str]]:
    """Esegue creazione o sola riduzione della baseline (dry-run di default)."""
    if baseline_path.exists():
        existing, excluded_files, excluded_dirs = load_baseline_data(baseline_path)
    else:
        existing, excluded_files, excluded_dirs = None, [], []
    all_counts, over_threshold, _ = scan_repository(root, excluded_files, excluded_dirs)
    empty_errors = check_non_empty(all_counts)
    if empty_errors:
        return 1, empty_errors
    next_files, refusals, decreases = plan_baseline_update(over_threshold, existing)
    if refusals:
        return 1, refusals
    if existing is None:
        if dry_run:
            return 0, [f"[SIMULAZIONE] Creerei la baseline in {baseline_path} con {len(next_files)} file oltre soglia."]
        _save_json(baseline_path, build_baseline_payload(next_files, excluded_files, excluded_dirs))
        return 0, [f"Creata baseline in {baseline_path} con {len(next_files)} file oltre soglia."]
    if not decreases:
        return 0, ["Nessun file da abbassare: la baseline resta invariata."]
    if dry_run:
        return 0, [f"[SIMULAZIONE] {line}" for line in decreases]
    _save_json(baseline_path, build_baseline_payload(next_files, excluded_files, excluded_dirs))
    return 0, decreases


def main(
    argv: list[str] | None = None, root: Path = PROJECT_ROOT, baseline_path: Path = BASELINE_PATH
) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Genera o riduce la baseline delle righe (in simulazione di default). "
            "Non consente mai di alzare valori esistenti o aggiungere nuovi file."
        )
    )
    parser.add_argument("--write", action="store_true", help="Salva la nuova baseline o riduzioni.")
    parser.add_argument("--dry-run", action="store_true", help="Simula senza scrivere (default).")
    args = parser.parse_args(argv)
    code, messages = write_baseline(root=root, baseline_path=baseline_path, dry_run=not args.write)
    stream = sys.stderr if code != 0 else sys.stdout
    for msg in messages:
        print(msg, file=stream)
    return code


def _write_lines(path: Path, count: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(f"riga {i}" for i in range(1, count + 1)) + "\n", encoding="utf-8")


class TestFileSizeRatchet(unittest.TestCase):
    def test_file_sizes_within_ratchet(self) -> None:
        baseline, excl_files, excl_dirs = load_baseline_data(BASELINE_PATH)
        all_counts, _, _ = scan_repository(PROJECT_ROOT, excl_files, excl_dirs)
        empty_errors = check_non_empty(all_counts)
        self.assertEqual(empty_errors, [], "\n" + "\n".join(empty_errors))
        violations = find_size_violations(all_counts, baseline)
        self.assertEqual(violations, [], "\n" + "\n".join(violations))

    def test_filenames_have_no_duplicate_suffix(self) -> None:
        _, excl_files, excl_dirs = load_baseline_data(BASELINE_PATH)
        _, _, bad_names = scan_repository(PROJECT_ROOT, excl_files, excl_dirs)
        violations = find_name_violations(bad_names)
        self.assertEqual(violations, [], "\n" + "\n".join(violations))

    def test_fails_when_zero_code_files_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            errors = check_non_empty(scan_repository(Path(tmp))[0])
            self.assertEqual(len(errors), 1)
            self.assertIn("Nessun file di codice trovato", errors[0])

    def test_check_catches_new_oversized_growth_and_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "core" / "new_big.py", 401)
            _write_lines(root / "script_radice.py", 405)
            _write_lines(root / "backend" / "legacy.py", 455)
            _write_lines(root / "tests" / "test_ok.py", 600)
            _write_lines(root / "ui" / "view_2.js", 10)
            _write_lines(root / "providers" / "panel_part2.js", 10)
            all_counts, _, bad_names = scan_repository(root)
            size_errors = find_size_violations(all_counts, {"backend/legacy.py": 450})
            name_errors = find_name_violations(bad_names)
            self.assertEqual(len(size_errors), 3)
            self.assertTrue(any("Nuovo file troppo lungo: core/new_big.py" in e for e in size_errors))
            self.assertTrue(any("Nuovo file troppo lungo: script_radice.py" in e for e in size_errors))
            self.assertTrue(any("File cresciuto oltre il limite storico: backend/legacy.py" in e for e in size_errors))
            self.assertEqual(len(name_errors), 2)
            self.assertTrue(any("ui/view_2.js" in e for e in name_errors))
            self.assertTrue(any("providers/panel_part2.js" in e for e in name_errors))

    def test_check_ignores_excluded_files_and_dirs_from_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bp = root / "tests" / "file_size_baseline.json"
            _save_json(bp, build_baseline_payload({}, ["gen/report.html"], ["archivio_vecchio"]))
            _write_lines(root / "gen" / "report.html", 1200)
            _write_lines(root / "archivio_vecchio" / "old.py", 900)
            _write_lines(root / "dist" / "copy.py", 900)
            _write_lines(root / "Output" / "setup.py", 900)
            _write_lines(root / "core" / "ok.py", 10)
            _, excl_files, excl_dirs = load_baseline_data(bp)
            all_counts, over_threshold, _ = scan_repository(root, excl_files, excl_dirs)
            self.assertEqual(all_counts, {"core/ok.py": 10})
            self.assertEqual(over_threshold, {})

    def test_check_ignores_non_code_and_binary_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "dev" / "manifest_lungo.json", 900)
            _write_lines(root / "frontend" / "note.md", 700)
            binary_path = root / "frontend" / "assets" / "logo.png"
            binary_path.parent.mkdir(parents=True, exist_ok=True)
            binary_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\xfe\xfd" * 100)
            self.assertEqual(scan_repository(root), ({}, {}, []))

    def test_write_creates_baseline_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bp = root / "tests" / "file_size_baseline.json"
            _write_lines(root / "core" / "big.py", 420)
            _write_lines(root / "tests" / "test_big.py", 610)
            _write_lines(root / "core" / "small.py", 50)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--dry-run"], root=root, baseline_path=bp), 0)
            self.assertFalse(bp.exists())
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--write"], root=root, baseline_path=bp), 0)
            self.assertEqual(load_baseline(bp), {"core/big.py": 420, "tests/test_big.py": 610})

    def test_write_lowers_and_prunes_existing_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bp = root / "tests" / "file_size_baseline.json"
            _save_json(bp, build_baseline_payload(
                {"backend/shrunk.py": 500, "backend/fixed.py": 430, "backend/deleted.py": 410},
                ["dev/gen.html"], ["legacy_skip"],
            ))
            _write_lines(root / "backend" / "shrunk.py", 440)
            _write_lines(root / "backend" / "fixed.py", 380)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--write"], root=root, baseline_path=bp), 0)
            self.assertEqual(load_baseline_data(bp), ({"backend/shrunk.py": 440}, ["dev/gen.html"], ["legacy_skip"]))

    def test_write_refuses_raising_existing_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bp = root / "tests" / "file_size_baseline.json"
            _save_json(bp, build_baseline_payload({"backend/legacy.py": 450}))
            original = bp.read_text(encoding="utf-8")
            _write_lines(root / "backend" / "legacy.py", 460)
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertNotEqual(main(["--write"], root=root, baseline_path=bp), 0)
            self.assertIn("Rifiutato: impossibile alzare il limite", err.getvalue())
            self.assertIn("COM-21", err.getvalue())
            self.assertEqual(bp.read_text(encoding="utf-8"), original)

    def test_write_refuses_adding_new_file_to_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bp = root / "tests" / "file_size_baseline.json"
            _save_json(bp, build_baseline_payload({"backend/legacy.py": 450}))
            original = bp.read_text(encoding="utf-8")
            _write_lines(root / "backend" / "legacy.py", 440)
            _write_lines(root / "backend" / "new_big.py", 405)
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertNotEqual(main(["--write"], root=root, baseline_path=bp), 0)
            self.assertIn("Rifiutato: impossibile aggiungere il nuovo file", err.getvalue())
            self.assertIn("backend/new_big.py", err.getvalue())
            self.assertEqual(bp.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    raise SystemExit(main())
