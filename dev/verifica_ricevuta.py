"""Verifica offline delle ricevute di revisione e della soglia righe DEV-17.

Uso:
  python dev/verifica_ricevuta.py --staged [--root <path>]
  python dev/verifica_ricevuta.py --tutti [--root <path>]
  python dev/verifica_ricevuta.py --impronta <file> [<file> ...] [--root <path>]
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    if __package__:
        from .verifica_ricevuta_parser import (
            Receipt,
            eol_only_mismatch,
            hash_matches,
            norm_path,
            parse_receipt,
            sha256_lf,
        )
    else:
        from verifica_ricevuta_parser import (
            Receipt,
            eol_only_mismatch,
            hash_matches,
            norm_path,
            parse_receipt,
            sha256_lf,
        )
except ImportError as exc:
    print(f"[RIFIUTATO] Modulo 'verifica_ricevuta_parser.py' mancante o non importabile: {exc}", file=sys.stderr)
    raise SystemExit(1) from None

COMMON_CRITICAL_PREFIXES = (".agents/", ".githooks/", "docs/governance/", "tests/accettazione/")
COMMON_CRITICAL_FILES = frozenset({
    "tests/test_file_size_ratchet.py",
    "dev/controllo_commit.py",
    "dev/controllo_segreti.py",
    "dev/verifica_ricevuta.py",
    "dev/verifica_ricevuta_parser.py",
    "dev/aree_critiche.json",
})
BASELINE_FILE = "tests/file_size_baseline.json"
AREA_CONFIG_FILE = "dev/aree_critiche.json"
RECEIPTS_DIR = "docs/revisioni"
BASELINE_KEYS = frozenset({"default_limit", "tests_limit", "excluded_dirs", "excluded_files", "files"})


@dataclass(frozen=True)
class AreaConfig:
    prefixes: tuple[str, ...]
    patterns: tuple[str, ...]
    files: frozenset[str]


def _git_bytes(root: Path, *args: str) -> tuple[int, bytes, bytes]:
    exe = shutil.which("git")
    if not exe:
        raise RuntimeError("git non trovato nel PATH.")
    proc = subprocess.run([exe, "-c", "core.quotepath=false", *args], cwd=str(root), capture_output=True, check=False)
    return int(proc.returncode), proc.stdout, proc.stderr


def _git_show(root: Path, spec: str) -> tuple[bool, bytes]:
    rc, out, _ = _git_bytes(root, "show", spec)
    return (rc == 0), out


def _find_replace_cycle(verde: list[Receipt]) -> list[str] | None:
    adj: dict[str, set[str]] = {}
    for rec in verde:
        adj.setdefault(rec.filename_lower, set()).update(rec.replaces)
    verde_names = set(adj)
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(adj.get(node, ())):
            if nxt not in verde_names:
                continue
            if state.get(nxt, 0) == 1:
                return stack[stack.index(nxt) :] + [nxt]
            if state.get(nxt, 0) == 0 and (found := dfs(nxt)) is not None:
                return found
        stack.pop()
        state[node] = 2
        return None

    for name in sorted(verde_names):
        if state.get(name, 0) == 0 and (found := dfs(name)) is not None:
            return found
    return None


def _load_receipts(root: Path) -> tuple[list[Receipt], list[str]]:
    rc, out, err = _git_bytes(root, "ls-files", "--cached", "-z", "--", f"{RECEIPTS_DIR}/")
    if rc != 0:
        raise RuntimeError(f"Impossibile elencare le ricevute in Git: {err.decode('utf-8', 'replace').strip()}")
    repo_name_lower = root.resolve().name.lower()
    raw: list[Receipt] = []
    for raw_p in out.split(b"\0"):
        rel = raw_p.decode("utf-8", errors="replace") if raw_p else ""
        if rel.lower().endswith(".md"):
            ok, blob = _git_show(root, f":{rel}")
            if ok:
                raw.append(parse_receipt(rel, blob, repo_name_lower))
    verde = [r for r in raw if r.status == "VERDE"]
    cycle = _find_replace_cycle(verde)
    if cycle is not None:
        return raw, [f"[RIFIUTATO] Ciclo di sostituzione rilevato tra ricevute VERDE: {' -> '.join(cycle)}."]
    verde_names = {r.filename_lower for r in verde}
    targeted = {t for r in verde for t in r.replaces if t in verde_names}
    roots = [r for r in verde if r.filename_lower not in targeted]
    superseded = {t for r in roots for t in r.replaces}
    receipts = [
        Receipt(r.path, r.filename_lower, "SOSPESA", r.replaces, r.entries, r.ignored_labels, r.errors)
        if (r.filename_lower in superseded and r.status != "SOSPESA")
        else r
        for r in raw
    ]
    return receipts, []


def _parse_area_blob(blob: bytes, label: str) -> tuple[AreaConfig | None, str | None]:
    try:
        data = json.loads(blob.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{AREA_CONFIG_FILE} ({label}) non valido (fail-closed): {exc}"
    if not isinstance(data, dict):
        return None, f"{AREA_CONFIG_FILE} ({label}) deve essere un oggetto JSON."
    for key in ("prefixes", "patterns", "files"):
        val = data.get(key, [])
        if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
            return None, f"{AREA_CONFIG_FILE} ({label}): campo '{key}' deve essere una lista di stringhe."
    prefixes = tuple(norm_path(x).rstrip("/") + "/" for x in data.get("prefixes", []) if norm_path(x))
    patterns = tuple(norm_path(x) for x in data.get("patterns", []) if norm_path(x))
    files = frozenset(norm_path(x) for x in data.get("files", []) if norm_path(x))
    return AreaConfig(prefixes, patterns, files), None


def _load_area_config(root: Path) -> tuple[AreaConfig | None, str | None]:
    prefixes: list[str] = []
    patterns: list[str] = []
    files: set[str] = set()
    for spec, label in ((f"HEAD:{AREA_CONFIG_FILE}", "HEAD"), (f":{AREA_CONFIG_FILE}", "staged")):
        ok, blob = _git_show(root, spec)
        if not ok:
            continue
        part, err = _parse_area_blob(blob, label)
        if err is not None or part is None:
            return None, err
        prefixes.extend(part.prefixes)
        patterns.extend(part.patterns)
        files.update(part.files)
    return AreaConfig(tuple(dict.fromkeys(prefixes)), tuple(dict.fromkeys(patterns)), frozenset(files)), None


def _is_critical(rel_lower: str, cfg: AreaConfig) -> bool:
    return (
        rel_lower in COMMON_CRITICAL_FILES
        or rel_lower in cfg.files
        or any(rel_lower.startswith(p) for p in COMMON_CRITICAL_PREFIXES)
        or any(rel_lower.startswith(p) for p in cfg.prefixes)
        or any(fnmatch.fnmatchcase(rel_lower, pat) for pat in cfg.patterns)
    )


def _is_valid_int_map(obj: object) -> bool:
    return isinstance(obj, dict) and all(
        isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0 for k, v in obj.items()
    )


def _evaluate_baseline_change(root: Path) -> tuple[bool, bool, str | None]:
    """Valuta DEV-17 su tests/file_size_baseline.json: (errore_duro, richiede_ricevuta, messaggio)."""
    ok_new, new_blob = _git_show(root, f":{BASELINE_FILE}")
    if not ok_new:
        return False, True, f"{BASELINE_FILE} rimosso: richiesta ricevuta verde del revisore."
    try:
        new_data = json.loads(new_blob.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return True, True, f"{BASELINE_FILE} corrotto o JSON non valido (fail-closed): {exc}"
    if not isinstance(new_data, dict) or not _is_valid_int_map(new_data.get("files")):
        return True, True, f"{BASELINE_FILE} privo di mappa 'files' valida (fail-closed)."
    ok_old, old_blob = _git_show(root, f"HEAD:{BASELINE_FILE}")
    if not ok_old:
        return False, True, f"{BASELINE_FILE} nuovo: richiesta ricevuta verde del revisore."
    try:
        old_data = json.loads(old_blob.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False, True, f"{BASELINE_FILE} in HEAD non leggibile: richiesta ricevuta verde."
    if not isinstance(old_data, dict) or not _is_valid_int_map(old_data.get("files")):
        return False, True, f"{BASELINE_FILE} in HEAD non valido: richiesta ricevuta verde."
    if set(new_data.keys()) != set(old_data.keys()) or not set(new_data.keys()).issubset(BASELINE_KEYS):
        return False, True, f"{BASELINE_FILE}: chiavi modificate (DEV-17)."
    for key in ("default_limit", "tests_limit", "excluded_dirs", "excluded_files"):
        if new_data.get(key) != old_data.get(key):
            return False, True, f"{BASELINE_FILE}: campo '{key}' modificato (DEV-17)."
    old_files: dict[str, int] = old_data["files"]
    for fname, new_val in new_data["files"].items():
        if fname not in old_files or new_val > old_files[fname]:
            return False, True, f"{BASELINE_FILE}: aggiunta o rialzo per '{fname}' (DEV-17)."
    return False, False, None


def _parse_staged_changes(root: Path) -> list[tuple[str, str, str | None]]:
    rc, out, err = _git_bytes(root, "diff", "--cached", "--name-status", "-M", "-z")
    if rc != 0:
        raise RuntimeError(f"git diff --cached fallito: {err.decode('utf-8', 'replace').strip()}")
    parts = [p.decode("utf-8", errors="replace") for p in out.split(b"\0") if p]
    changes: list[tuple[str, str, str | None]] = []
    i = 0
    while i < len(parts):
        code = parts[i][0]
        if code in ("R", "C") and i + 2 < len(parts):
            changes.append((code, parts[i + 1], parts[i + 2]))
            i += 3
        elif i + 1 < len(parts):
            changes.append((code, parts[i + 1], None))
            i += 2
        else:
            break
    return changes


def _receipt_warnings(active: list[Receipt], repo_name: str) -> list[str]:
    return [
        f"[AVVISO] {rec.path}: sezione impronte ignorata per etichetta '# {label}' (repository corrente: '{repo_name}')."
        for rec in active
        for label in rec.ignored_labels
    ]


def _verify_staged(root: Path) -> tuple[int, list[str]]:
    cfg, cfg_err = _load_area_config(root)
    if cfg_err is not None or cfg is None:
        return 1, [f"[RIFIUTATO] {cfg_err}"]
    receipts, load_errors = _load_receipts(root)
    active = [r for r in receipts if r.status == "VERDE"]
    changes = _parse_staged_changes(root)
    errors = list(load_errors)
    errors.extend(f"[RIFIUTATO] {r.path}: {msg}" for r in active for msg in r.errors)
    warnings = _receipt_warnings(active, root.resolve().name)
    for code, path_a, path_b in changes:
        norm_a = norm_path(path_a)
        if code == "D":
            errors.extend(f"[RIFIUTATO] Cancellazione di '{path_a}' coperto da {r.path}." for r in active if norm_a in r.entries)
            if norm_a.startswith(f"{RECEIPTS_DIR}/"):
                errors.append(f"[RIFIUTATO] Cancellazione ricevuta '{path_a}' non consentita (marcare SOSPESA).")
            if _is_critical(norm_a, cfg) or norm_a == BASELINE_FILE:
                errors.append(f"[RIFIUTATO] Cancellazione area critica o baseline '{path_a}' richiede ricevuta aggiornata.")
            continue
        if code == "R" and path_b is not None:
            errors.extend(f"[RIFIUTATO] Rinomina '{path_a}' -> '{path_b}' (coperto da {r.path})." for r in active if norm_a in r.entries)
            if norm_a.startswith(f"{RECEIPTS_DIR}/"):
                errors.append(f"[RIFIUTATO] Rinomina ricevuta '{path_a}' non consentita (marcare SOSPESA).")
            if _is_critical(norm_a, cfg) or norm_a == BASELINE_FILE:
                errors.append(f"[RIFIUTATO] Rinomina area critica o baseline '{path_a}' -> '{path_b}' bloccata.")
            target_path = path_b
        else:
            target_path = path_b if (code == "C" and path_b is not None) else path_a
        norm_t = norm_path(target_path)
        if norm_t.startswith(f"{RECEIPTS_DIR}/"):
            continue
        ok, blob = _git_show(root, f":{target_path}")
        if not ok:
            errors.append(f"[RIFIUTATO] Blob staged non leggibile per '{target_path}'.")
            continue
        actual_sha = sha256_lf(blob)
        covering = [r for r in active if norm_t in r.entries]
        for rec in covering:
            if not hash_matches(rec.entries[norm_t], actual_sha):
                errors.append(f"[RIFIUTATO] Impronta divergente per '{target_path}' rispetto a {rec.path} (atteso {rec.entries[norm_t][:16]}, staged {actual_sha[:16]}).")
        needs_receipt = _is_critical(norm_t, cfg)
        if norm_t == BASELINE_FILE:
            hard_err, req_rec, msg = _evaluate_baseline_change(root)
            if hard_err:
                errors.append(f"[RIFIUTATO] {msg}")
                continue
            needs_receipt = needs_receipt or req_rec
        if needs_receipt and not any(hash_matches(r.entries[norm_t], actual_sha) for r in covering):
            errors.append(f"[RIFIUTATO] Area critica '{target_path}' senza ricevuta VERDE con impronta corrispondente.")
    if errors:
        errors.extend(warnings)
        errors.append("RICEVUTE NON CONFORMI: ottenere verifica e ricevuta verde del revisore esterno prima del commit.")
        return 1, errors
    return 0, [*warnings, f"[OK] Verifica ricevute staged superata ({len(active)} ricevute attive, {len(changes)} file in commit)."]


def _verify_all(root: Path) -> tuple[int, list[str]]:
    cfg, cfg_err = _load_area_config(root)
    if cfg_err is not None or cfg is None:
        return 1, [f"[RIFIUTATO] {cfg_err}"]
    receipts, load_errors = _load_receipts(root)
    active = [r for r in receipts if r.status == "VERDE"]
    rc, out, err = _git_bytes(root, "ls-files", "--cached", "-z")
    if rc != 0:
        raise RuntimeError(f"git ls-files fallito: {err.decode('utf-8', 'replace').strip()}")
    tracked = [p.decode("utf-8", errors="replace") for p in out.split(b"\0") if p]
    tracked_map = {norm_path(p): p for p in tracked}
    covered: set[str] = set()
    errors = list(load_errors)
    warnings = _receipt_warnings(active, root.resolve().name)
    for rec in active:
        errors.extend(f"[RIFIUTATO] {rec.path}: {msg}" for msg in rec.errors)
        for norm_p, exp_hex in rec.entries.items():
            covered.add(norm_p)
            real_p = tracked_map.get(norm_p)
            if real_p is None:
                errors.append(f"[RIFIUTATO] {rec.path}: file mancante in indice '{norm_p}'.")
                continue
            ok, blob = _git_show(root, f":{real_p}")
            if not ok or not hash_matches(exp_hex, sha256_lf(blob)):
                actual = sha256_lf(blob)[:16] if ok else "ASSENTE"
                eol_note = " (differenza solo di fine riga CRLF/LF)" if (ok and eol_only_mismatch(exp_hex, blob)) else ""
                errors.append(f"[RIFIUTATO] {rec.path}: impronta divergente per '{real_p}' (atteso {exp_hex[:16]}, indice {actual}){eol_note}.")
    uncovered = [p for p in tracked if not norm_path(p).startswith(f"{RECEIPTS_DIR}/") and norm_path(p) not in covered]
    lines = list(errors) + list(warnings) + [f"[INFO] Ricevute attive: {len(active)} | Ricevute totali: {len(receipts)} | File tracciati non coperti: {len(uncovered)}"]
    lines.extend(f"  - {p}" for p in uncovered)
    return (1 if errors else 0), lines


def _compute_impronte(root: Path, raw_paths: list[str]) -> tuple[int, list[str], list[str]]:
    root_resolved = root.resolve()
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []
    for raw in raw_paths:
        candidate = Path(raw) if Path(raw).is_absolute() else (Path.cwd() / raw)
        resolved = candidate.resolve()
        try:
            rel = resolved.relative_to(root_resolved)
        except ValueError:
            stderr_lines.append(f"[ERRORE] File fuori dal repository: '{raw}'.")
            continue
        if not resolved.exists():
            stderr_lines.append(f"[ERRORE] File mancante: '{raw}'.")
            continue
        if not resolved.is_file():
            stderr_lines.append(f"[ERRORE] Percorso non valido (cartella o file non regolare): '{raw}'.")
            continue
        stdout_lines.append(f"{sha256_lf(resolved.read_bytes())[:16]}  {rel.as_posix()}")
    return (1 if stderr_lines else 0), stdout_lines, stderr_lines


def _resolve_repo_root(arg_root: Path | None) -> Path:
    if arg_root is not None:
        return arg_root
    rc, out, err = _git_bytes(Path.cwd(), "rev-parse", "--show-toplevel")
    if rc != 0:
        raise RuntimeError(f"Non in un repository Git: {err.decode('utf-8', 'replace').strip()}")
    top = out.decode("utf-8", errors="replace").strip()
    if not top:
        raise RuntimeError("git rev-parse --show-toplevel ha restituito percorso vuoto.")
    return Path(top)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verifica offline ricevute di revisione e soglia DEV-17.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true", help="Verifica i blob staged nel commit corrente.")
    mode.add_argument("--tutti", action="store_true", help="Verifica tutte le ricevute attive e i file non coperti.")
    mode.add_argument("--impronta", nargs="+", metavar="FILE", help="Stampa impronte SHA-256 normalizzate LF pronte per le ricevute.")
    parser.add_argument("--root", type=Path, default=None, help="Radice del repository Git (default: toplevel).")
    args = parser.parse_args(argv)
    try:
        root = _resolve_repo_root(args.root)
        if args.impronta is not None:
            rc, out_lines, err_lines = _compute_impronte(root, args.impronta)
            if out_lines:
                print("\n".join(out_lines), file=sys.stdout)
            if err_lines:
                print("\n".join(err_lines), file=sys.stderr)
            return rc
        rc, lines = _verify_staged(root) if args.staged else _verify_all(root)
    except Exception as exc:  # noqa: BLE001 - fail-closed
        print(f"[RIFIUTATO] Errore imprevisto in verifica_ricevuta.py: {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines), file=(sys.stderr if rc != 0 else sys.stdout))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
