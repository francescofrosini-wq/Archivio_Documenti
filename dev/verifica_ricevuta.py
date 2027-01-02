"""Verifica offline delle ricevute di revisione e della soglia righe DEV-17.

Uso:
  python dev/verifica_ricevuta.py --staged [--root <path>]
  python dev/verifica_ricevuta.py --tutti [--root <path>]
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

COMMON_CRITICAL_PREFIXES = (".agents/", ".githooks/", "docs/governance/", "tests/accettazione/")
COMMON_CRITICAL_FILES = frozenset({
    "tests/test_file_size_ratchet.py",
    "dev/controllo_commit.py",
    "dev/controllo_segreti.py",
    "dev/verifica_ricevuta.py",
    "dev/aree_critiche.json",
})
BASELINE_FILE = "tests/file_size_baseline.json"
AREA_CONFIG_FILE = "dev/aree_critiche.json"
RECEIPTS_DIR = "docs/revisioni"
BASELINE_KEYS = frozenset({"default_limit", "tests_limit", "excluded_dirs", "excluded_files", "files"})
_HASH_LINE_RE = re.compile(r"^([0-9a-fA-F]{16,64})\s+(.+?)\s*$")
_ESITO_LINE_RE = re.compile(r"^\s*-\s*\*\*(Esito(?:\s+complessivo|\s+revisore)?):\*\*\s*(.+)$", re.IGNORECASE)
_SOST_LINE_RE = re.compile(r"^\s*-\s*\*\*Sostituisce:\*\*\s*(.+)$", re.IGNORECASE)
_SOST_INLINE_RE = re.compile(r"(?<!non\s)sostituisce\s+[^.,;)]*?([A-Za-z0-9_.\-]+\.md)", re.IGNORECASE)
_MD_FILE_RE = re.compile(r"([A-Za-z0-9_.\-]+\.md)", re.IGNORECASE)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


@dataclass(frozen=True)
class Receipt:
    path: str
    filename_lower: str
    status: str  # VERDE | SOSPESA | ROSSO | ALTRO
    replaces: frozenset[str]
    entries: dict[str, str]


@dataclass(frozen=True)
class AreaConfig:
    prefixes: tuple[str, ...]
    patterns: tuple[str, ...]
    files: frozenset[str]


def _norm_path(raw: str) -> str:
    cleaned = raw.strip().strip("`'\"").replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/").lower()


def _sha256_lf(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest().lower()


def _git_bytes(root: Path, *args: str) -> tuple[int, bytes, bytes]:
    exe = shutil.which("git")
    if not exe:
        raise RuntimeError("git non trovato nel PATH.")
    proc = subprocess.run([exe, "-c", "core.quotepath=false", *args], cwd=str(root), capture_output=True, check=False)
    return int(proc.returncode), proc.stdout, proc.stderr


def _git_show(root: Path, spec: str) -> tuple[bool, bytes]:
    rc, out, _ = _git_bytes(root, "show", spec)
    return (rc == 0), out


def _repo_label_name(header: str) -> str:
    parts = [p.strip() for p in re.split(r"[\\/]+", header.strip().strip("`'\"")) if p.strip()]
    return parts[-1].lower() if parts else ""


def _parse_esito_status(esito_raw: str) -> str:
    cleaned = re.sub(r"~~.*?~~", "", esito_raw)
    cleaned = re.sub(r"\([^)]*\)", "", cleaned)
    low = cleaned.lower()
    if "sospesa" in low:
        return "SOSPESA"
    if re.search(r"\bnon\s+verde\b", low):
        return "ROSSO"
    if "verde" in low or "🟢" in cleaned:
        return "VERDE"
    if "rosso" in low or "🔴" in cleaned:
        return "ROSSO"
    return "ALTRO"


def _extract_impronte(lines: list[str], repo_name_lower: str) -> dict[str, str]:
    in_section, section_level, in_fence, fence_char = False, 0, False, ""
    current_repo: str | None = None
    entries: dict[str, str] = {}
    for line in lines:
        if not in_section:
            m = _HEADING_RE.match(line)
            if m and "impront" in m.group(2).lower():
                in_section, section_level = True, len(m.group(1))
            continue
        fm = _FENCE_RE.match(line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence, fence_char = True, marker[0]
            elif marker[0] == fence_char:
                in_fence = False
            continue
        if not in_fence:
            m = _HEADING_RE.match(line)
            if m and len(m.group(1)) <= section_level:
                break
            continue
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            current_repo = _repo_label_name(stripped[1:])
            continue
        if current_repo is not None and current_repo != repo_name_lower:
            continue
        hm = _HASH_LINE_RE.match(stripped)
        if hm:
            entries[_norm_path(hm.group(2))] = hm.group(1).lower()
    return entries


def _parse_receipt(rel_path: str, data: bytes, repo_name_lower: str) -> Receipt:
    lines = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").splitlines()
    fname_low = Path(rel_path).name.lower()
    status, replaces = "ALTRO", set()
    for line in lines:
        if _HEADING_RE.match(line) and "impront" in line.lower():
            break
        em = _ESITO_LINE_RE.match(line)
        if em:
            val = em.group(2)
            status = _parse_esito_status(val)
            replaces.update(m.group(1).lower() for m in _SOST_INLINE_RE.finditer(val) if m.group(1).lower() != fname_low)
            continue
        rm = _SOST_LINE_RE.match(line)
        if rm:
            replaces.update(c.lower() for c in _MD_FILE_RE.findall(rm.group(1)) if c.lower() != fname_low)
    return Receipt(rel_path, fname_low, status, frozenset(replaces), _extract_impronte(lines, repo_name_lower))


def _load_receipts(root: Path) -> list[Receipt]:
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
                raw.append(_parse_receipt(rel, blob, repo_name_lower))
    superseded = {name for rec in raw if rec.status == "VERDE" for name in rec.replaces}
    return [
        Receipt(r.path, r.filename_lower, "SOSPESA", r.replaces, r.entries) if (r.filename_lower in superseded and r.status != "SOSPESA") else r
        for r in raw
    ]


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
    prefixes = tuple(_norm_path(x).rstrip("/") + "/" for x in data.get("prefixes", []) if _norm_path(x))
    patterns = tuple(_norm_path(x) for x in data.get("patterns", []) if _norm_path(x))
    files = frozenset(_norm_path(x) for x in data.get("files", []) if _norm_path(x))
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


def _hash_matches(expected_hex: str, actual_sha64: str) -> bool:
    return actual_sha64.startswith(expected_hex.lower())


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


def _verify_staged(root: Path) -> tuple[int, list[str]]:
    cfg, cfg_err = _load_area_config(root)
    if cfg_err is not None or cfg is None:
        return 1, [f"[RIFIUTATO] {cfg_err}"]
    active = [r for r in _load_receipts(root) if r.status == "VERDE"]
    changes = _parse_staged_changes(root)
    errors: list[str] = []
    for code, path_a, path_b in changes:
        norm_a = _norm_path(path_a)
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
        norm_t = _norm_path(target_path)
        if norm_t.startswith(f"{RECEIPTS_DIR}/"):
            continue
        ok, blob = _git_show(root, f":{target_path}")
        if not ok:
            errors.append(f"[RIFIUTATO] Blob staged non leggibile per '{target_path}'.")
            continue
        actual_sha = _sha256_lf(blob)
        covering = [r for r in active if norm_t in r.entries]
        for rec in covering:
            if not _hash_matches(rec.entries[norm_t], actual_sha):
                errors.append(f"[RIFIUTATO] Impronta divergente per '{target_path}' rispetto a {rec.path} (atteso {rec.entries[norm_t][:16]}, staged {actual_sha[:16]}).")
        needs_receipt = _is_critical(norm_t, cfg)
        if norm_t == BASELINE_FILE:
            hard_err, req_rec, msg = _evaluate_baseline_change(root)
            if hard_err:
                errors.append(f"[RIFIUTATO] {msg}")
                continue
            needs_receipt = needs_receipt or req_rec
        if needs_receipt and not any(_hash_matches(r.entries[norm_t], actual_sha) for r in covering):
            errors.append(f"[RIFIUTATO] Area critica '{target_path}' senza ricevuta VERDE con impronta corrispondente.")
    if errors:
        errors.append("RICEVUTE NON CONFORMI: ottenere verifica e ricevuta verde del revisore esterno prima del commit.")
        return 1, errors
    return 0, [f"[OK] Verifica ricevute staged superata ({len(active)} ricevute attive, {len(changes)} file in commit)."]


def _verify_all(root: Path) -> tuple[int, list[str]]:
    cfg, cfg_err = _load_area_config(root)
    if cfg_err is not None or cfg is None:
        return 1, [f"[RIFIUTATO] {cfg_err}"]
    receipts = _load_receipts(root)
    active = [r for r in receipts if r.status == "VERDE"]
    rc, out, err = _git_bytes(root, "ls-files", "--cached", "-z")
    if rc != 0:
        raise RuntimeError(f"git ls-files fallito: {err.decode('utf-8', 'replace').strip()}")
    tracked = [p.decode("utf-8", errors="replace") for p in out.split(b"\0") if p]
    tracked_map = {_norm_path(p): p for p in tracked}
    covered: set[str] = set()
    errors: list[str] = []
    for rec in active:
        for norm_p, exp_hex in rec.entries.items():
            covered.add(norm_p)
            real_p = tracked_map.get(norm_p)
            if real_p is None:
                errors.append(f"[RIFIUTATO] {rec.path}: file mancante in indice '{norm_p}'.")
                continue
            ok, blob = _git_show(root, f":{real_p}")
            if not ok or not _hash_matches(exp_hex, _sha256_lf(blob)):
                actual = _sha256_lf(blob)[:16] if ok else "ASSENTE"
                errors.append(f"[RIFIUTATO] {rec.path}: impronta divergente per '{real_p}' (atteso {exp_hex[:16]}, indice {actual}).")
    uncovered = [p for p in tracked if not _norm_path(p).startswith(f"{RECEIPTS_DIR}/") and _norm_path(p) not in covered]
    lines = list(errors) + [f"[INFO] Ricevute attive: {len(active)} | Ricevute totali: {len(receipts)} | File tracciati non coperti: {len(uncovered)}"]
    lines.extend(f"  - {p}" for p in uncovered)
    return (1 if errors else 0), lines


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
    parser.add_argument("--root", type=Path, default=None, help="Radice del repository Git (default: toplevel).")
    args = parser.parse_args(argv)
    try:
        root = _resolve_repo_root(args.root)
        rc, lines = _verify_staged(root) if args.staged else _verify_all(root)
    except Exception as exc:  # noqa: BLE001 - fail-closed
        print(f"[RIFIUTATO] Errore imprevisto in verifica_ricevuta.py: {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines), file=(sys.stderr if rc != 0 else sys.stdout))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
