"""Verifica meccanica (sola lettura) di un audit subagent COM-21 tramite transcript_full.jsonl.

Controlli eseguiti:
  1. Usa preferibilmente transcript_full.jsonl (non vuoto, evita falsi positivi di truncated_fields).
  2. Verifica il livello modello effettivo su OGNI evento PLANNER_RESPONSE (mai most_common,
     nessuna promozione automatica di 'pro' nudo, conflitti di livello -> INVALIDO).
  3. Verifica eventuali subagent figli e nipoti avviati con invoke_subagent (fail-closed se
     il log figlio e' mancante o illeggibile, salvo --allow-missing-child-logs).
  4. Richiede esplicitamente --expected-files oppure --git-diff-base (inclusi staged/unstaged/untracked).
  5. Verifica correlazione call_id (o FIFO non ambiguo), righe JSON corrotte, header Showing lines
     ancorato, copertura contigua 1..T su read_file e coerenza con la lunghezza attuale del file.
  6. Normalizza percorsi Windows (unquote JSON, rimozione \\\\?\\, normcase, slash coerenti).

Codici di uscita:
  0 -> VALIDO (tutti i controlli superati)
  1 -> INVALIDO (modello insufficiente/ambiguo, JSON corrotto, figli/file mancanti o parziali)
  2 -> ERRORE d'uso, PermissionError o transcript non leggibile
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Sequence, Set, Tuple

MODEL_RANK: Dict[str, int] = {
    "flash-lite": 1,
    "flash": 1,
    "low": 1,
    "medium": 2,
    "high": 3,
    "xhigh": 4,
}
_MODEL_TOKEN_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("xhigh", re.compile(r"(?:^|[-_\s(])xhigh(?:$|[-_\s)])")),
    ("high", re.compile(r"(?:^|[-_\s(])high(?:$|[-_\s)])")),
    ("medium", re.compile(r"(?:^|[-_\s(])medium(?:$|[-_\s)])")),
    ("low", re.compile(r"(?:^|[-_\s(])low(?:$|[-_\s)])")),
    ("flash-lite", re.compile(r"(?:^|[-_\s(])flash[-_ ]lite(?:$|[-_\s)])")),
    ("flash", re.compile(r"(?:^|[-_\s(])flash(?![-_ ]lite)(?:$|[-_\s)])")),
]

_MODEL_FAMILY_PREFIX_RE = re.compile(r"^(?:gemini|claude|gpt|orchestrator)(?:[-_\s]|$)")
_ALWAYS_MUTATING_TOOLS = {
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "delete_file",
}
_SHELL_TOOLS = {"run_command"}
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)

_SHOWING_LINES_RE = re.compile(r"^Showing lines\s+(\d+)-(\d+)\s+of\s+(\d+)\b", re.MULTILINE)
_TRUNCATED_CONTENT_RE = re.compile(
    r"(?:^<truncated\b|The tool's output was truncated|Content truncated by|"
    r"Content truncated due to byte limit|truncated by the byte limit|"
    r"^Partial read\s*\(lines\s+\d+-\d+\s+of\s+\d+\)|truncated at the \d+-byte limit|^\[truncated\]$)",
    re.IGNORECASE | re.MULTILINE,
)
_TRUNCATED_LINE_START_RE = re.compile(
    r"^(?:<truncated\b|\[truncated\]$|The tool's output was truncated|Content truncated (?:by|due to)|"
    r"Partial read\s*\(lines\s+\d+-\d+\s+of\s+\d+\)|\(truncated at the \d+-byte limit)",
    re.IGNORECASE,
)
_SUBAGENT_ID_RE = re.compile(
    r'\\?"conversation_?[Ii]d\\?"\s*:\s*\\?"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\\?"',
    re.IGNORECASE,
)
_TOOL_ERROR_PREFIX_RE = re.compile(r"^\s*(?:Encountered error|Error:|\[ERROR\]|Tool failed)", re.IGNORECASE)


def find_git_exe() -> str:
    """Individua git nel PATH o nei percorsi standard Windows."""
    found = shutil.which("git")
    if found:
        return found
    candidates = [
        Path(r"C:\Program Files\Git\cmd\git.exe"),
        Path(r"C:\Program Files (x86)\Git\cmd\git.exe"),
    ]
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        candidates.append(Path(local_app) / "Programs" / "Git" / "cmd" / "git.exe")
    for cand in candidates:
        if cand.exists():
            return str(cand)
    return "git"


def model_level_from_name(raw_model: str, allow_bare_level: bool = False) -> Optional[str]:
    """Estrae il livello normalizzato da un modello noto; ritorna None se assente, sconosciuto o ambiguo."""
    low = (raw_model or "").strip().lower()
    if not low:
        return None
    if not allow_bare_level and not _MODEL_FAMILY_PREFIX_RE.match(low):
        return None
    if allow_bare_level and low not in MODEL_RANK and not _MODEL_FAMILY_PREFIX_RE.match(low):
        return None
    matched = [token for token, pat in _MODEL_TOKEN_PATTERNS if pat.search(low)]
    if not matched:
        return None
    ranks = {MODEL_RANK[tok] for tok in matched}
    if len(ranks) > 1:
        # Stringhe ambigue tipo "xhigh-downgraded-low" falliscono chiuso.
        return None
    return matched[0]


def model_meets_minimum(raw_model: str, min_model: str) -> bool:
    """Ritorna True solo se il livello estratto raggiunge o supera la soglia richiesta."""
    actual = model_level_from_name(raw_model, allow_bare_level=False)
    required = model_level_from_name(min_model, allow_bare_level=True)
    if actual is None or required is None:
        return False
    return MODEL_RANK[actual] >= MODEL_RANK[required]


def _unquote_value(value: Any) -> str:
    """Rimuove eventuali doppie virgolette JSON annidate nei parametri tool."""
    text = str(value or "").strip()
    for _ in range(2):
        if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                text = text[1:-1]
                continue
            if isinstance(parsed, str):
                text = parsed.strip()
                continue
        break
    return text


def _strip_windows_extended_prefix(path_str: str) -> str:
    if path_str.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\"):
        return path_str[4:]
    return path_str


def normalize_path_key(raw_path: str, project_root: Optional[Path] = None) -> str:
    """Normalizza percorsi Windows/POSIX (rimuove \\\\?\\, risolve relative, case-insensitive su Windows)."""
    cleaned = _strip_windows_extended_prefix(_unquote_value(raw_path)).replace("/", os.sep).replace("\\", os.sep)
    if not cleaned:
        return ""
    p = Path(cleaned)
    if not p.is_absolute() and project_root is not None:
        p = project_root / p
    try:
        resolved = os.path.realpath(str(p)) if p.exists() else os.path.normpath(str(p))
    except OSError:
        resolved = os.path.normpath(str(p))
    return os.path.normcase(os.path.normpath(resolved))


def _split_lf_lines(text: str) -> List[str]:
    """Divide il testo solo su newline standard (evita split spuri su \\x0c/\\u2028)."""
    if not text:
        return []
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    parts = norm.split("\n")
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def _resolve_transcript_path(raw_path: Path, allow_compact_log: bool = False) -> Tuple[Path, bool]:
    """Preferisce transcript_full.jsonl non vuoto; fallisce se esiste ma e' 0 byte (salvo allow_compact_log)."""
    if raw_path.name == "transcript.jsonl":
        full_candidate = raw_path.with_name("transcript_full.jsonl")
        try:
            size = full_candidate.stat().st_size
        except (FileNotFoundError, NotADirectoryError):
            return raw_path, False
        except PermissionError as exc:
            raise PermissionError(
                f"Accesso negato al transcript completo (PermissionError): {full_candidate}"
            ) from exc
        except OSError:
            return raw_path, False
        if size > 0:
            return full_candidate, True
        if not allow_compact_log:
            raise RuntimeError(
                f"Transcript completo presente ma vuoto (0 byte): {full_candidate}. "
                "Usa --allow-compact-log solo se esplicitamente autorizzato."
            )
        return raw_path, False
    return raw_path, raw_path.name == "transcript_full.jsonl"


def _ranges_cover_file(ranges: List[Tuple[int, int]], total_lines: int) -> bool:
    """Controlla che gli intervalli [start, end] (inclusivi) coprano in modo contiguo 1..total_lines."""
    if total_lines == 0:
        return True
    if total_lines < 0 or not ranges:
        return False
    merged: List[Tuple[int, int]] = []
    for start, end in sorted(ranges):
        if end < start:
            continue
        if not merged or start > merged[-1][1] + 1:
            merged.append((start, end))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
    if not merged:
        return False
    return merged[0][0] <= 1 and merged[0][1] >= total_lines


def _split_nul_paths(raw: str) -> List[str]:
    return [item for item in raw.split("\0") if item]


def _collect_git_diff_details(
    base_ref: str,
    project_root: Path,
    include_working_tree: bool = True,
) -> Tuple[List[str], List[str]]:
    """Ottiene (file da leggere, file eliminati) rispetto a base_ref."""
    cleaned_ref = (base_ref or "").strip()
    if not cleaned_ref or cleaned_ref.startswith("-"):
        raise RuntimeError(f"Ref Git base non valido: {base_ref!r}")
    git_exe = find_git_exe()

    try:
        verify = subprocess.run(
            [git_exe, "rev-parse", "--verify", "--end-of-options", f"{cleaned_ref}^{{commit}}"],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        if verify.returncode != 0:
            detail = verify.stderr.strip() or verify.stdout.strip() or f"exit {verify.returncode}"
            raise RuntimeError(f"Ref Git inesistente '{cleaned_ref}': {detail}")

        diff_target = cleaned_ref if include_working_tree else f"{cleaned_ref}...HEAD"
        res = subprocess.run(
            [
                git_exe,
                "-c",
                "core.quotepath=false",
                "diff",
                "-z",
                "--name-only",
                "--diff-filter=ACMRT",
                diff_target,
            ],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        if res.returncode != 0:
            detail = res.stderr.strip() or res.stdout.strip() or f"exit {res.returncode}"
            raise RuntimeError(f"git diff fallito per '{cleaned_ref}': {detail}")
        files = _split_nul_paths(res.stdout)

        del_res = subprocess.run(
            [
                git_exe,
                "-c",
                "core.quotepath=false",
                "diff",
                "-z",
                "--name-only",
                "--diff-filter=D",
                diff_target,
            ],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        if del_res.returncode != 0:
            detail = del_res.stderr.strip() or del_res.stdout.strip() or f"exit {del_res.returncode}"
            raise RuntimeError(f"git diff (deleted) fallito per '{cleaned_ref}': {detail}")
        deleted_files = _split_nul_paths(del_res.stdout)

        if include_working_tree:
            untracked = subprocess.run(
                [
                    git_exe,
                    "-c",
                    "core.quotepath=false",
                    "ls-files",
                    "-z",
                    "--others",
                    "--exclude-standard",
                ],
                cwd=str(project_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=False,
            )
            if untracked.returncode != 0:
                detail = untracked.stderr.strip() or untracked.stdout.strip() or f"exit {untracked.returncode}"
                raise RuntimeError(f"git ls-files (untracked) fallito: {detail}")
            files.extend(_split_nul_paths(untracked.stdout))
    except subprocess.SubprocessError as exc:
        raise RuntimeError(f"Errore/timeout comando git per '{cleaned_ref}': {exc}") from exc

    # Preserva ordine senza duplicati
    dedup: List[str] = []
    seen: Set[str] = set()
    for item in files:
        key = normalize_path_key(item, project_root=project_root)
        if key and key not in seen:
            seen.add(key)
            dedup.append(item)
    return dedup, deleted_files


def _collect_git_diff_files(
    base_ref: str,
    project_root: Path,
    include_working_tree: bool = True,
) -> List[str]:
    """Ottiene i file modificati rispetto a base_ref (sicuro da option injection e quotepath)."""
    files, _ = _collect_git_diff_details(base_ref, project_root, include_working_tree=include_working_tree)
    return files


def _extract_call_id(obj: Dict[str, Any]) -> str:
    for field in ("call_id", "tool_call_id", "id"):
        val = obj.get(field)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _is_generic_error(ev: Dict[str, Any], content: str) -> bool:
    if ev.get("is_error") is True:
        return True
    status = str(ev.get("status") or "").strip().lower()
    if status in ("error", "failed", "failure"):
        return True
    if ev.get("error"):
        return True
    return bool(_TOOL_ERROR_PREFIX_RE.match(content))


def _resolve_target_path(raw_path: str, project_root: Optional[Path]) -> Optional[Path]:
    cleaned = _strip_windows_extended_prefix(_unquote_value(raw_path)).replace("/", os.sep).replace("\\", os.sep)
    if not cleaned:
        return None
    p = Path(cleaned)
    if not p.is_absolute() and project_root is not None:
        p = project_root / p
    return p


def _is_binary_file(path: Path) -> bool:
    try:
        if not path.is_file():
            return False
        with path.open("rb") as fh:
            chunk = fh.read(8192)
        return b"\x00" in chunk
    except OSError:
        return False


def _count_disk_lines(raw_path: str, project_root: Optional[Path]) -> Optional[int]:
    p = _resolve_target_path(raw_path, project_root)
    if p is None:
        return None
    try:
        if not p.is_file():
            return None
        return len(_split_lf_lines(p.read_text(encoding="utf-8-sig", errors="replace")))
    except OSError:
        return None


def inspect_transcript(
    transcript_path: Path,
    min_model: str,
    expected_files: Sequence[str],
    project_root: Optional[Path] = None,
    allow_missing_child_logs: bool = False,
    allow_compact_log: bool = False,
    skip_binary: bool = False,
    allow_shell: bool = False,
    _visited_ids: Optional[Set[str]] = None,
    _is_child: bool = False,
) -> Dict[str, Any]:
    """Analizza un transcript subagent (sola lettura) e restituisce un esito strutturato."""
    if not _is_child and not expected_files:
        raise RuntimeError("L'elenco dei file attesi e' vuoto: impossibile validare la copertura.")

    expected_map: Dict[str, str] = {}
    if not _is_child:
        for ef in expected_files:
            norm_ef = normalize_path_key(ef, project_root=project_root)
            if norm_ef:
                expected_map[norm_ef] = ef
        if not expected_map:
            raise RuntimeError("Nessun percorso file valido in --expected-files dopo la normalizzazione.")

    resolved_path, is_full_log = _resolve_transcript_path(transcript_path, allow_compact_log=allow_compact_log)
    try:
        if not resolved_path.exists():
            raise FileNotFoundError(f"Transcript non trovato: {resolved_path}")
        lines = _split_lf_lines(resolved_path.read_text(encoding="utf-8-sig", errors="replace"))
    except PermissionError as exc:
        raise PermissionError(f"Accesso negato al transcript (PermissionError): {resolved_path}") from exc

    norm_self = normalize_path_key(str(resolved_path))
    if _visited_ids is None:
        _visited_ids = set()
    _visited_ids.add(norm_self)

    models_seen: List[str] = []
    insufficient_models: List[str] = []
    child_ids: List[str] = []
    mutating_tools: List[str] = []
    shell_commands_count = 0
    saw_call_id = False
    saw_no_call_id = False
    pending_by_id: Dict[str, Dict[str, Any]] = {}
    seen_call_ids: Set[str] = set()
    pending_fifo: Deque[Tuple[Dict[str, Any], bool]] = deque()
    read_ranges: Dict[str, List[Tuple[int, int]]] = {}
    file_totals: Dict[str, int] = {}
    disk_totals: Dict[str, int] = {}
    truncated_reads: Set[str] = set()
    byte_offset_reads: Set[str] = set()
    failed_reads: Set[str] = set()
    malformed_lines = 0
    correlation_errors = 0
    planner_events = 0

    for raw_line in lines:
        if not raw_line.strip():
            continue
        try:
            ev = json.loads(raw_line)
        except json.JSONDecodeError:
            malformed_lines += 1
            continue
        if not isinstance(ev, dict):
            malformed_lines += 1
            continue

        ev_type = ev.get("type")
        if ev_type == "PLANNER_RESPONSE":
            # Tutte le risposte del turno precedente devono essere arrivate prima del nuovo turno.
            if pending_fifo:
                correlation_errors += len(pending_fifo)
                pending_fifo.clear()
            planner_events += 1
            raw_model = str(ev.get("model") or "").strip()
            models_seen.append(raw_model or "<ASSENTE>")
            if not model_meets_minimum(raw_model, min_model):
                insufficient_models.append(raw_model or "<ASSENTE>")

            raw_calls = ev.get("tool_calls")
            if raw_calls is None:
                continue
            if not isinstance(raw_calls, list):
                malformed_lines += 1
                continue
            valid_calls: List[Dict[str, Any]] = []
            for tc in raw_calls:
                if not isinstance(tc, dict):
                    malformed_lines += 1
                    continue
                valid_calls.append(tc)
            turn_parallel_fifo = len(valid_calls) > 1
            for tc in valid_calls:
                cid = _extract_call_id(tc)
                if cid:
                    saw_call_id = True
                    if cid in pending_by_id or cid in seen_call_ids:
                        # ID duplicato in volo o riutilizzato: mai sovrascrivere silenziosamente.
                        correlation_errors += 1
                    seen_call_ids.add(cid)
                    pending_by_id[cid] = tc
                else:
                    saw_no_call_id = True
                    pending_fifo.append((tc, turn_parallel_fifo))

        elif ev_type == "GENERIC":
            resp_id = _extract_call_id(ev)
            tc: Optional[Dict[str, Any]] = None
            from_parallel_fifo = False
            if resp_id:
                saw_call_id = True
                if resp_id in pending_by_id:
                    tc = pending_by_id.pop(resp_id)
                else:
                    # call_id orfano o riutilizzato anche se pending e' vuoto.
                    correlation_errors += 1
                    continue
            elif pending_fifo and not pending_by_id and not saw_call_id:
                # Modalita' FIFO verificata (formato nativo Antigravity senza call_id).
                tc, from_parallel_fifo = pending_fifo.popleft()
            elif pending_fifo or pending_by_id:
                # Misto ID + senza ID nello stesso log: fallisci chiuso.
                correlation_errors += 1
                if pending_fifo:
                    pending_fifo.popleft()
                continue
            else:
                correlation_errors += 1
                continue

            tc_name = str(tc.get("name") or "")
            raw_args = tc.get("args")
            if raw_args is None:
                args: Dict[str, Any] = {}
            elif isinstance(raw_args, dict):
                args = raw_args
            else:
                malformed_lines += 1
                continue
            content = str(ev.get("content") or "")
            is_err = _is_generic_error(ev, content)

            if from_parallel_fifo and not is_err:
                has_exit_code = "exit_code" in ev
                if (tc_name in _SHELL_TOOLS) != has_exit_code:
                    correlation_errors += 1
                    continue

            if tc_name in _ALWAYS_MUTATING_TOOLS:
                if tc_name not in mutating_tools:
                    mutating_tools.append(tc_name)
                continue

            if tc_name in _SHELL_TOOLS:
                shell_commands_count += 1
                if not allow_shell and tc_name not in mutating_tools:
                    mutating_tools.append(tc_name)
                continue

            if tc_name == "invoke_subagent":
                for cid in _SUBAGENT_ID_RE.findall(content):
                    cid_low = cid.lower()
                    if cid_low not in child_ids:
                        child_ids.append(cid_low)
                continue

            if tc_name != "read_file":
                continue

            raw_file_arg = str(args.get("Path") or "")
            norm_path = normalize_path_key(raw_file_arg, project_root=project_root)
            if not norm_path:
                continue

            if is_err:
                failed_reads.add(norm_path)
                continue

            content_lines = _split_lf_lines(content)
            header_lines = content_lines[:4]
            tail3 = content_lines[max(4, len(content_lines) - 3) :] if len(content_lines) > 4 else []
            outer_tail = (
                content_lines[max(4, len(content_lines) - 10) : max(4, len(content_lines) - 3)]
                if len(content_lines) > 7
                else []
            )
            envelope = "\n".join(header_lines + tail3)
            if args.get("ByteOffset") not in (None, "", 0, "0"):
                byte_offset_reads.add(norm_path)
            if _TRUNCATED_CONTENT_RE.search(envelope) or any(
                _TRUNCATED_LINE_START_RE.match(ln.strip()) for ln in outer_tail
            ):
                truncated_reads.add(norm_path)

            header = "\n".join(header_lines)
            match = _SHOWING_LINES_RE.search(header)
            if match:
                start_line = int(match.group(1))
                end_line = int(match.group(2))
                total_lines = int(match.group(3))
                read_ranges.setdefault(norm_path, []).append((start_line, end_line))
                file_totals[norm_path] = max(file_totals.get(norm_path, 0), total_lines)
                disk_len = _count_disk_lines(raw_file_arg, project_root)
                if disk_len is not None:
                    disk_totals[norm_path] = max(disk_totals.get(norm_path, 0), disk_len)
                    if from_parallel_fifo and total_lines != disk_len:
                        # Guardia anti-inversione FIFO: righe dichiarate devono combaciare col file su disco.
                        correlation_errors += 1
            elif "empty" in header.lower():
                disk_len = _count_disk_lines(raw_file_arg, project_root)
                if disk_len == 0:
                    read_ranges.setdefault(norm_path, [])
                    file_totals[norm_path] = 0
                    disk_totals[norm_path] = 0
                elif from_parallel_fifo and disk_len is not None:
                    correlation_errors += 1

    # Chiamate rimaste appese a EOF o mix ID/no-ID invalidano la verifica.
    if pending_by_id or pending_fifo:
        correlation_errors += len(pending_by_id) + len(pending_fifo)
    if saw_call_id and saw_no_call_id:
        correlation_errors += 1
    if saw_call_id and saw_no_call_id:
        correlation_mode = "mixed"
    elif saw_call_id:
        correlation_mode = "call_id"
    elif saw_no_call_id:
        correlation_mode = "fifo_antigravity"
    else:
        correlation_mode = "none"

    fully_read_keys: Set[str] = set()
    partial_keys: Set[str] = set()
    grown_keys: Set[str] = set()
    for path_key, ranges in read_ranges.items():
        reported_total = file_totals.get(path_key, 0)
        actual_disk = disk_totals.get(path_key)
        target_total = max(reported_total, actual_disk) if actual_disk is not None else reported_total
        if path_key in truncated_reads or path_key in byte_offset_reads:
            partial_keys.add(path_key)
        elif actual_disk is not None and actual_disk > reported_total and not _ranges_cover_file(ranges, actual_disk):
            grown_keys.add(path_key)
            partial_keys.add(path_key)
        elif _ranges_cover_file(ranges, target_total):
            fully_read_keys.add(path_key)
        else:
            partial_keys.add(path_key)

    binary_keys: Set[str] = set()
    skipped_binary: List[str] = []
    for norm, orig in expected_map.items():
        tp = _resolve_target_path(orig, project_root)
        if tp is not None and _is_binary_file(tp):
            binary_keys.add(norm)
            if skip_binary:
                skipped_binary.append(orig)

    text_expected_map = {
        norm: orig for norm, orig in expected_map.items() if not (skip_binary and norm in binary_keys)
    }
    binary_expected = [orig for norm, orig in expected_map.items() if norm in binary_keys and not skip_binary]
    missing_files = [
        orig
        for norm, orig in text_expected_map.items()
        if norm not in binary_keys and norm not in fully_read_keys and norm not in partial_keys
    ]
    partial_expected = [orig for norm, orig in text_expected_map.items() if norm in partial_keys]
    covered_expected = [orig for norm, orig in text_expected_map.items() if norm in fully_read_keys]
    failed_expected = [orig for norm, orig in text_expected_map.items() if norm in failed_reads]
    grown_expected = [orig for norm, orig in text_expected_map.items() if norm in grown_keys]

    # Controlla ricorsivamente eventuali subagent figli e nipoti (fail-closed)
    child_failures: List[str] = []
    if child_ids:
        valid_brain = (
            resolved_path.parent.name == "logs"
            and resolved_path.parent.parent.name == ".system_generated"
            and bool(_UUID_RE.match(resolved_path.parent.parent.parent.name))
        )
        if not valid_brain:
            for cid in child_ids:
                child_failures.append(f"{cid}: struttura cartella transcript non valida per localizzare i log figli")
        else:
            brain_dir = resolved_path.parent.parent.parent.parent
            for cid in child_ids:
                child_full = brain_dir / cid / ".system_generated" / "logs" / "transcript_full.jsonl"
                child_compact = brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl"
                try:
                    full_exists = False
                    full_size = 0
                    try:
                        full_size = child_full.stat().st_size
                        full_exists = True
                    except (FileNotFoundError, NotADirectoryError):
                        full_exists = False
                    if full_exists and full_size == 0 and not allow_compact_log:
                        child_failures.append(f"{cid}: transcript_full.jsonl figlio presente ma vuoto (0 byte)")
                        continue
                    child_path = child_full if (full_exists and full_size > 0) else child_compact
                    try:
                        child_path.stat()
                    except (FileNotFoundError, NotADirectoryError):
                        if not allow_missing_child_logs:
                            child_failures.append(f"{cid}: transcript figlio mancante o fuori percorso")
                        continue
                except OSError as exc:
                    child_failures.append(f"{cid}: transcript figlio inaccessibile ({exc})")
                    continue

                norm_child = normalize_path_key(str(child_path))
                if norm_child in _visited_ids:
                    continue
                try:
                    child_res = inspect_transcript(
                        child_path,
                        min_model=min_model,
                        expected_files=[],
                        project_root=project_root,
                        allow_missing_child_logs=allow_missing_child_logs,
                        allow_compact_log=allow_compact_log,
                        skip_binary=skip_binary,
                        allow_shell=allow_shell,
                        _visited_ids=_visited_ids,
                        _is_child=True,
                    )
                    if not child_res["valid"]:
                        joined = " | ".join(child_res["reasons"]) or "non conforme"
                        child_failures.append(f"{cid}: {joined}")
                except (OSError, RuntimeError) as exc:
                    child_failures.append(f"{cid}: transcript figlio non leggibile ({exc})")

    reasons: List[str] = []
    if planner_events == 0:
        reasons.append("Nessun evento PLANNER_RESPONSE trovato (transcript vuoto o non valido).")
    if malformed_lines:
        reasons.append(f"Rilevate {malformed_lines} righe/strutture JSON malformate nel transcript.")
    if correlation_errors:
        reasons.append(f"Rilevati {correlation_errors} errori di correlazione chiamata/risposta tool.")
    if mutating_tools:
        reasons.append(f"Tool mutanti o shell rilevati durante audit sola-lettura: {', '.join(sorted(mutating_tools))}.")
    if insufficient_models:
        uniq_bad = sorted(set(insufficient_models))
        reasons.append(f"Modello sotto soglia ({min_model}) o ambiguo/non riconosciuto rilevato in: {', '.join(uniq_bad)}.")
    if binary_expected:
        reasons.append(f"File binari attesi non verificabili con read_file (usa --skip-binary se verificati a parte): {', '.join(binary_expected)}.")
    if failed_expected:
        reasons.append(f"Chiamate read_file fallite sui file attesi: {', '.join(failed_expected)}.")
    if missing_files:
        reasons.append(f"File attesi MAI letti con read_file: {', '.join(missing_files)}.")
    if partial_expected:
        reasons.append(f"File attesi letti SOLO parzialmente/troncati/ByteOffset: {', '.join(partial_expected)}.")
    if grown_expected:
        reasons.append(f"File cresciuti su disco dopo la lettura del subagent: {', '.join(grown_expected)}.")
    if child_failures:
        reasons.append(f"Subagent figli/nipoti non conformi: {'; '.join(child_failures)}.")

    return {
        "valid": not reasons,
        "transcript_used": str(resolved_path),
        "is_full_log": is_full_log,
        "min_model": min_model,
        "planner_events": planner_events,
        "malformed_lines": malformed_lines,
        "correlation_errors": correlation_errors,
        "correlation_mode": correlation_mode,
        "mutating_tools": sorted(mutating_tools),
        "shell_commands_count": shell_commands_count,
        "models_unique": sorted(set(models_seen)),
        "insufficient_models": sorted(set(insufficient_models)),
        "covered_expected": covered_expected,
        "partial_expected": partial_expected,
        "missing_files": missing_files,
        "failed_expected": failed_expected,
        "grown_expected": grown_expected,
        "binary_expected": binary_expected,
        "skipped_binary": skipped_binary,
        "child_subagents_checked": child_ids,
        "reasons": reasons,
    }


def _print_report(result: Dict[str, Any]) -> None:
    status = "VALIDO" if result["valid"] else "INVALIDO"
    print(f"=== VERIFICA AUDIT SUBAGENT: {status} ===")
    print(f"Transcript: {result['transcript_used']} (full_log={result['is_full_log']})")
    if not result["is_full_log"]:
        print("[AVVISO] Usato transcript.jsonl compatto (transcript_full.jsonl assente o autorizzato).")
    print(f"Modello minimo richiesto: {result['min_model']}")
    print(f"Modelli effettivi rilevati ({result['planner_events']} turni): {', '.join(result['models_unique']) or 'NESSUNO'}")
    print(f"File attesi letti interi: {len(result['covered_expected'])}")
    print(f"File attesi parziali/troncati: {len(result['partial_expected'])}")
    print(f"File attesi mai letti: {len(result['missing_files'])}")
    if result.get("deleted_files"):
        print(f"File eliminati nel diff (esclusi da read_file): {len(result['deleted_files'])}")
    if result.get("skipped_binary"):
        print(f"File binari esclusi (--skip-binary): {len(result['skipped_binary'])}")
    if result.get("correlation_mode") == "fifo_antigravity":
        print("[INFO] Correlazione FIFO Antigravity verificata (zero call_id nel log; guardie 1:1 + exit_code + total_lines==disk_len).")
    if result.get("shell_commands_count"):
        note = "consentiti con --allow-shell (verificare sandbox sola-lettura)" if not result.get("mutating_tools") or "run_command" not in result.get("mutating_tools", []) else "bloccanti"
        print(f"[INFO] Comandi shell (run_command) rilevati: {result['shell_commands_count']} ({note}).")
    if result.get("mutating_tools"):
        print(f"Tool mutanti rilevati: {', '.join(result['mutating_tools'])}")
    if result["malformed_lines"]:
        print(f"Righe JSON malformate: {result['malformed_lines']}")
    if result["correlation_errors"]:
        print(f"Errori correlazione tool: {result['correlation_errors']}")
    if result["reasons"]:
        print("Motivi INVALIDO:")
        for reason in result["reasons"]:
            print(f"  - {reason}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verifica meccanica in sola lettura di un audit COM-21.")
    parser.add_argument("transcript", help="Percorso di transcript_full.jsonl (o transcript.jsonl).")
    parser.add_argument(
        "--min-model",
        required=True,
        choices=["high", "xhigh"],
        help="Livello minimo richiesto per COM-21 (high ordinario, xhigh critico).",
    )
    src_group = parser.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--expected-files", nargs="+", help="Elenco esplicito dei file da verificare come letti interi.")
    src_group.add_argument("--git-diff-base", help="Ref Git base per calcolare i file modificati (inclusi staged/unstaged/untracked).")
    parser.add_argument("--committed-only", action="store_true", help="Con --git-diff-base confronta solo <ref>...HEAD.")
    parser.add_argument("--allow-missing-child-logs", action="store_true", help="Non fallire se il log di un subagent figlio e' assente.")
    parser.add_argument("--allow-compact-log", action="store_true", help="Consente fallback a transcript.jsonl se transcript_full.jsonl e' 0 byte.")
    parser.add_argument("--skip-binary", action="store_true", help="Esclude file binari (con byte NUL) dalla verifica read_file.")
    parser.add_argument("--allow-shell", action="store_true", help="Consente run_command (es. subagent research in sandbox sola-lettura), mantenendo bloccati i tool di scrittura.")
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parent.parent), help="Radice repository per normalizzare i percorsi.")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root)
    try:
        deleted_files: List[str] = []
        if args.git_diff_base:
            expected_files, deleted_files = _collect_git_diff_details(
                args.git_diff_base,
                project_root,
                include_working_tree=not args.committed_only,
            )
        else:
            expected_files = list(args.expected_files)
        if not expected_files:
            raise RuntimeError("L'elenco dei file attesi e' vuoto: impossibile validare la copertura.")
        result = inspect_transcript(
            Path(args.transcript),
            min_model=args.min_model,
            expected_files=expected_files,
            project_root=project_root,
            allow_missing_child_logs=args.allow_missing_child_logs,
            allow_compact_log=args.allow_compact_log,
            skip_binary=args.skip_binary,
            allow_shell=args.allow_shell,
        )
        result["deleted_files"] = deleted_files
    except (FileNotFoundError, PermissionError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        if args.json:
            print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"[ERRORE] {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        _print_report(result)
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
