"""Test ratchet sulle dimensioni dei file e sui nomi duplicati (_2/_part2).

Verifica automatica:
- conta le righe in Python con splitlines() (incluse le righe vuote) sui soli file di codice
  (.py, .js, .mjs, .css, .html, .bat, .ps1) in backend/, frontend/, tests/, dev/;
- ignora file non di codice (.json, .txt, .md, immagini/binari) e i file generati
  (dev/cruscotto_note.html, docs/mappa_moduli.md);
- vieta nuovi file oltre 400 righe (600 in tests/);
- impedisce ai file gia' elencati in tests/file_size_baseline.json di crescere;
- vieta nomi file che terminano con _2 o _partN (es. _part2);
- consente via CLI (--write) SOLO la creazione iniziale della baseline o l'abbassamento/rimozione
  di voci esistenti, rifiutando aumenti o aggiunte di nuovi file.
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

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = PROJECT_ROOT / "tests" / "file_size_baseline.json"
SCANNED_DIRS = ("backend", "frontend", "tests", "dev")
CODE_EXTENSIONS = frozenset({".py", ".js", ".mjs", ".css", ".html", ".bat", ".ps1"})
EXCLUDED_FILES = frozenset({"dev/cruscotto_note.html", "docs/mappa_moduli.md"})
SKIP_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "node_modules"})
DEFAULT_LIMIT = 400
TESTS_LIMIT = 600
FORBIDDEN_SUFFIX_RE = re.compile(r"(_2|_part\d+)$", re.IGNORECASE)


def limit_for_relpath(rel_path: str) -> int:
    return TESTS_LIMIT if rel_path.startswith("tests/") else DEFAULT_LIMIT


def count_lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def scan_repository(root: Path = PROJECT_ROOT) -> tuple[dict[str, int], dict[str, int], list[str]]:
    """Restituisce (tutti_i_file, file_oltre_soglia, file_con_nome_vietato)."""
    all_counts: dict[str, int] = {}
    over_threshold: dict[str, int] = {}
    bad_names: list[str] = []

    for dirname in SCANNED_DIRS:
        base = root / dirname
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if any(part in SKIP_DIR_NAMES for part in path.parts):
                continue
            rel_path = path.relative_to(root).as_posix()
            if rel_path in EXCLUDED_FILES:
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


def load_baseline(baseline_path: Path = BASELINE_PATH) -> dict[str, int]:
    if not baseline_path.exists():
        raise FileNotFoundError(
            f"Elenco di riferimento mancante ({baseline_path}). "
            "Crearlo prima con: python tests/test_file_size_ratchet.py --write"
        )
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise ValueError(
            f"Elenco di riferimento non valido ({baseline_path}): manca la sezione 'files'."
        )
    files: dict[str, int] = {}
    for key, value in data["files"].items():
        if not isinstance(key, str) or not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(
                f"Voce non valida nell'elenco di riferimento: {key!r} -> {value!r}."
            )
        files[key] = value
    return files


def find_size_violations(all_counts: dict[str, int], baseline: dict[str, int]) -> list[str]:
    """Segnala nuovi file oltre soglia e file di riferimento cresciuti."""
    errors: list[str] = []
    for rel_path, current in sorted(all_counts.items()):
        limit = limit_for_relpath(rel_path)
        if rel_path in baseline:
            allowed = baseline[rel_path]
            if current > allowed:
                diff = current - allowed
                errors.append(
                    f"File cresciuto oltre il limite storico: {rel_path} "
                    f"({current} righe invece di al massimo {allowed}, +{diff} righe). "
                    "Prima di aggiungere altra logica, estrai un modulo riutilizzabile. "
                    "Alzare il limite richiede il parere del revisore COM-21."
                )
        elif current > limit:
            diff = current - limit
            errors.append(
                f"Nuovo file troppo lungo: {rel_path} "
                f"({current} righe, limite massimo {limit}, +{diff} righe). "
                "Dividi la logica in moduli piu' piccoli prima di chiudere il blocco."
            )
    return errors


def find_name_violations(bad_names: list[str]) -> list[str]:
    return [
        f"Nome file non ammesso (suffisso duplicato tipo _2 o _part2): {rel_path}. "
        "Usa un nome chiaro che descriva la funzione del modulo."
        for rel_path in sorted(bad_names)
    ]


def build_baseline_payload(files: dict[str, int]) -> dict[str, object]:
    return {
        "default_limit": DEFAULT_LIMIT,
        "tests_limit": TESTS_LIMIT,
        "scanned_dirs": list(SCANNED_DIRS),
        "excluded_files": sorted(EXCLUDED_FILES),
        "files": dict(sorted(files.items())),
    }


def plan_baseline_update(
    over_threshold: dict[str, int],
    baseline_path: Path = BASELINE_PATH,
) -> tuple[bool, dict[str, int], list[str], list[str]]:
    """Prepara l'aggiornamento della baseline.

    Restituisce (esisteva_gia, nuovi_valori, rifiuti, modifiche_in_calo).
    """
    if not baseline_path.exists():
        return False, dict(sorted(over_threshold.items())), [], []

    existing = load_baseline(baseline_path)
    refusals: list[str] = []
    decreases: list[str] = []
    updated: dict[str, int] = {}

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
            decreases.append(
                f"Rimosso (ora entro soglia o eliminato): {rel_path} (era {allowed} righe)"
            )

    return True, updated, refusals, decreases


def write_baseline(
    root: Path = PROJECT_ROOT,
    baseline_path: Path = BASELINE_PATH,
    dry_run: bool = True,
) -> tuple[int, list[str]]:
    """Esegue creazione o sola riduzione della baseline (dry-run di default)."""
    _, over_threshold, _ = scan_repository(root)
    existed, next_files, refusals, decreases = plan_baseline_update(over_threshold, baseline_path)

    if refusals:
        return 1, refusals

    if not existed:
        if dry_run:
            return 0, [
                f"[SIMULAZIONE] Creerei la baseline in {baseline_path} "
                f"con {len(next_files)} file oltre soglia."
            ]
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        payload = build_baseline_payload(next_files)
        baseline_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0, [f"Creata baseline in {baseline_path} con {len(next_files)} file oltre soglia."]

    if not decreases:
        return 0, ["Nessun file da abbassare: la baseline resta invariata."]

    if dry_run:
        return 0, [f"[SIMULAZIONE] {line}" for line in decreases]

    payload = build_baseline_payload(next_files)
    baseline_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0, decreases


def main(
    argv: list[str] | None = None,
    root: Path = PROJECT_ROOT,
    baseline_path: Path = BASELINE_PATH,
) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Genera o riduce la baseline delle righe (in simulazione di default). "
            "Non consente mai di alzare valori esistenti o aggiungere nuovi file."
        )
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Salva realmente la nuova baseline iniziale o le sole riduzioni.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Mostra solo cosa verrebbe fatto senza scrivere su disco (predefinito).",
    )
    args = parser.parse_args(argv)
    dry_run = not args.write

    code, messages = write_baseline(root=root, baseline_path=baseline_path, dry_run=dry_run)
    stream = sys.stderr if code != 0 else sys.stdout
    for msg in messages:
        print(msg, file=stream)
    return code


def _write_lines(path: Path, count: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(f"riga {i}" for i in range(1, count + 1)) + "\n", encoding="utf-8")


class TestFileSizeRatchet(unittest.TestCase):
    def test_file_sizes_within_ratchet(self) -> None:
        all_counts, _, _ = scan_repository(PROJECT_ROOT)
        baseline = load_baseline(BASELINE_PATH)
        violations = find_size_violations(all_counts, baseline)
        self.assertEqual(violations, [], "\n" + "\n".join(violations))

    def test_filenames_have_no_duplicate_suffix(self) -> None:
        _, _, bad_names = scan_repository(PROJECT_ROOT)
        violations = find_name_violations(bad_names)
        self.assertEqual(violations, [], "\n" + "\n".join(violations))

    def test_check_catches_new_oversized_growth_and_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "backend" / "new_big.py", 401)
            _write_lines(root / "backend" / "legacy.py", 455)
            _write_lines(root / "tests" / "test_ok.py", 600)
            _write_lines(root / "frontend" / "view_2.js", 10)
            _write_lines(root / "frontend" / "panel_part2.js", 10)

            all_counts, _, bad_names = scan_repository(root)
            size_errors = find_size_violations(all_counts, {"backend/legacy.py": 450})
            name_errors = find_name_violations(bad_names)

            self.assertEqual(len(size_errors), 2)
            self.assertTrue(any("Nuovo file troppo lungo: backend/new_big.py" in e for e in size_errors))
            self.assertTrue(any("File cresciuto oltre il limite storico: backend/legacy.py" in e for e in size_errors))
            self.assertEqual(len(name_errors), 2)
            self.assertTrue(any("frontend/view_2.js" in e for e in name_errors))
            self.assertTrue(any("frontend/panel_part2.js" in e for e in name_errors))

    def test_check_ignores_excluded_generated_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "dev" / "cruscotto_note.html", 1200)
            all_counts, over_threshold, _ = scan_repository(root)
            self.assertNotIn("dev/cruscotto_note.html", all_counts)
            self.assertEqual(over_threshold, {})

    def test_check_ignores_non_code_and_binary_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "dev" / "manifest_lungo.json", 900)
            _write_lines(root / "frontend" / "note.md", 700)
            binary_path = root / "frontend" / "assets" / "logo.png"
            binary_path.parent.mkdir(parents=True, exist_ok=True)
            binary_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\xfe\xfd" * 100)

            all_counts, over_threshold, bad_names = scan_repository(root)
            self.assertEqual(all_counts, {})
            self.assertEqual(over_threshold, {})
            self.assertEqual(bad_names, [])

    def test_write_creates_baseline_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline_path = root / "tests" / "file_size_baseline.json"
            _write_lines(root / "backend" / "big.py", 420)
            _write_lines(root / "tests" / "test_big.py", 610)
            _write_lines(root / "backend" / "small.py", 50)

            out = io.StringIO()
            with redirect_stdout(out):
                code_dry = main(["--dry-run"], root=root, baseline_path=baseline_path)
            self.assertEqual(code_dry, 0)
            self.assertFalse(baseline_path.exists())

            out = io.StringIO()
            with redirect_stdout(out):
                code_write = main(["--write"], root=root, baseline_path=baseline_path)
            self.assertEqual(code_write, 0)
            self.assertTrue(baseline_path.exists())
            saved = load_baseline(baseline_path)
            self.assertEqual(saved, {"backend/big.py": 420, "tests/test_big.py": 610})

    def test_write_lowers_and_prunes_existing_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline_path = root / "tests" / "file_size_baseline.json"
            initial = build_baseline_payload(
                {
                    "backend/shrunk.py": 500,
                    "backend/fixed.py": 430,
                    "backend/deleted.py": 410,
                }
            )
            baseline_path.parent.mkdir(parents=True, exist_ok=True)
            baseline_path.write_text(json.dumps(initial, indent=2) + "\n", encoding="utf-8")

            _write_lines(root / "backend" / "shrunk.py", 440)
            _write_lines(root / "backend" / "fixed.py", 380)

            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["--write"], root=root, baseline_path=baseline_path)
            self.assertEqual(code, 0)
            saved = load_baseline(baseline_path)
            self.assertEqual(saved, {"backend/shrunk.py": 440})

    def test_write_refuses_raising_existing_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline_path = root / "tests" / "file_size_baseline.json"
            original_text = json.dumps(build_baseline_payload({"backend/legacy.py": 450}), indent=2) + "\n"
            baseline_path.parent.mkdir(parents=True, exist_ok=True)
            baseline_path.write_text(original_text, encoding="utf-8")

            _write_lines(root / "backend" / "legacy.py", 460)

            err = io.StringIO()
            with redirect_stderr(err):
                code = main(["--write"], root=root, baseline_path=baseline_path)
            self.assertNotEqual(code, 0)
            self.assertIn("Rifiutato: impossibile alzare il limite", err.getvalue())
            self.assertIn("COM-21", err.getvalue())
            self.assertEqual(baseline_path.read_text(encoding="utf-8"), original_text)

    def test_write_refuses_adding_new_file_to_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline_path = root / "tests" / "file_size_baseline.json"
            original_text = json.dumps(build_baseline_payload({"backend/legacy.py": 450}), indent=2) + "\n"
            baseline_path.parent.mkdir(parents=True, exist_ok=True)
            baseline_path.write_text(original_text, encoding="utf-8")

            _write_lines(root / "backend" / "legacy.py", 440)
            _write_lines(root / "backend" / "new_big.py", 405)

            err = io.StringIO()
            with redirect_stderr(err):
                code = main(["--write"], root=root, baseline_path=baseline_path)
            self.assertNotEqual(code, 0)
            self.assertIn("Rifiutato: impossibile aggiungere il nuovo file", err.getvalue())
            self.assertIn("backend/new_big.py", err.getvalue())
            self.assertEqual(baseline_path.read_text(encoding="utf-8"), original_text)


if __name__ == "__main__":
    raise SystemExit(main())
