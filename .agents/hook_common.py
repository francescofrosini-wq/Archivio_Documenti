"""Funzioni condivise per i lucchetti automatici in `.agents/`."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

MODEL_RANK: dict[str, int] = {
    "flash-lite": 1,
    "flash_lite": 1,
    "flash": 1,
    "low": 1,
    "medium": 2,
    "high": 3,
    "xhigh": 4,
}
_MODEL_FAMILY_PREFIX_RE = re.compile(r"^(?:gemini|claude|gpt|orchestrator)(?:[-_\s]|$)")
_MODEL_TOKEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("xhigh", re.compile(r"(?:^|[-_\s(])xhigh(?:$|[-_\s)])")),
    ("high", re.compile(r"(?:^|[-_\s(])high(?:$|[-_\s)])")),
    ("medium", re.compile(r"(?:^|[-_\s(])medium(?:$|[-_\s)])")),
    ("low", re.compile(r"(?:^|[-_\s(])low(?:$|[-_\s)])")),
    ("flash-lite", re.compile(r"(?:^|[-_\s(])flash[-_ ]lite(?:$|[-_\s)])")),
    ("flash", re.compile(r"(?:^|[-_\s(])flash(?![-_ ]lite)(?:$|[-_\s)])")),
]
_REDUCED_AUDIT_RE = re.compile(r"^ACCETTO AUDIT RIDOTTO ([^\s*]+)$")
_REDUCED_AUDIT_FORBIDDEN = frozenset({"all", "branch", "main", "master"})
_CRITICAL_AUDIT_RE = re.compile(
    r"\b(?:crittografia|cifratura|crypto\w*|encrypt\w*|decrypt\w*|cipher\w*|"
    r"sicurezza|security|migrazion\w*|migrat\w*|dpapi|passphrase|keychain|"
    r"pre[-_\s]?rilascio|pre[-_\s]?release|critico|critical)\b",
    re.IGNORECASE,
)
_AUDIT_CALL_RE = re.compile(
    r"\b(?:com[-_\s]?21|audit\w*|auditor\w*|avvocat[oa]\s+del\s+diavolo|devil'?s\s+advocate|"
    r"revisore|revisione|review\w*|pre[-_\s]?controllo|controllo\s+qualit\w*|quality\s+gate|"
    r"checker|ispezion\w*|security\s+check\w*|code\s+check\w*)\b",
    re.IGNORECASE,
)
_REVIEWER_PREFIXES = ("tests/accettazione/", "docs/revisioni/")


def read_hook_stdin() -> tuple[dict[str, Any] | None, str | None]:
    """Legge il JSON da stdin; ritorna (payload, errore) senza sollevare eccezioni."""
    try:
        raw = sys.stdin.read()
    except OSError as exc:
        return None, f"Errore lettura stdin: {exc}"
    if not raw or not raw.strip():
        return None, "Payload stdin vuoto."
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"JSON stdin non valido: {exc}"
    if not isinstance(data, dict):
        return None, "Payload stdin non e' un oggetto JSON."
    return data, None


def extract_user_lines(raw_text: Any) -> list[str]:
    """Normalizza il testo utente rimuovendo <USER_REQUEST> e blocchi tecnici finali."""
    text = str(raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("<USER_REQUEST>"):
        end_idx = text.find("</USER_REQUEST>")
        if end_idx != -1:
            text = text[len("<USER_REQUEST>") : end_idx]
        else:
            text = text[len("<USER_REQUEST>") :]
        if text.startswith("\n"):
            text = text[1:]
    text = text.rstrip("\n")
    if not text:
        return []
    return text.split("\n")


def is_segue_message(raw_text: Any) -> bool:
    """Ritorna True se l'ultima riga esatta del messaggio e' SEGUE."""
    lines = extract_user_lines(raw_text)
    return bool(lines) and lines[-1] == "SEGUE"


def is_stop_message(raw_text: Any) -> bool:
    """Ritorna True se il messaggio contiene la riga esatta STOP."""
    return any(line == "STOP" for line in extract_user_lines(raw_text))


def is_reviewer_first_message(raw_text: Any) -> bool:
    """Ritorna True se la prima riga esatta del messaggio e' RUOLO REVISORE."""
    lines = extract_user_lines(raw_text)
    return bool(lines) and lines[0] == "RUOLO REVISORE"


def parse_autorizzo(raw_text: Any) -> tuple[bool, list[str] | None]:
    """Verifica se il messaggio autorizza la scrittura (AUTORIZZO o AUTORIZZO <elenco>)."""
    if is_segue_message(raw_text):
        return False, None
    lines = extract_user_lines(raw_text)
    if not lines:
        return False, None
    first = lines[0]
    if first == "AUTORIZZO":
        return True, None
    if not first.startswith("AUTORIZZO "):
        return False, None
    rest = first[len("AUTORIZZO ") :]
    if not rest or rest != rest.strip() or "*" in rest or "?" in rest:
        return False, None
    tokens = [tok.strip() for tok in re.split(r"[\s,]+", rest) if tok.strip()]
    if not tokens:
        return False, None
    return True, tokens


def parse_reduced_audit(raw_text: Any) -> str | None:
    """Estrae il lotto dalla riga esatta ACCETTO AUDIT RIDOTTO <lotto>, se valida."""
    if is_segue_message(raw_text):
        return None
    for line in extract_user_lines(raw_text):
        match = _REDUCED_AUDIT_RE.match(line)
        if match:
            lotto = match.group(1)
            if lotto.lower() not in _REDUCED_AUDIT_FORBIDDEN:
                return lotto
    return None


def _resolve_transcript_candidate(raw_path: str) -> Path | None:
    cleaned = str(raw_path or "").strip()
    if not cleaned:
        return None
    p = Path(cleaned)
    if p.name == "transcript.jsonl":
        full = p.with_name("transcript_full.jsonl")
        try:
            if full.is_file() and full.stat().st_size > 0:
                return full
        except OSError:
            pass
    return p if p.is_file() else None


def _read_transcript_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    tpath = _resolve_transcript_candidate(str(payload.get("transcriptPath") or ""))
    if tpath is None:
        return []
    events: list[dict[str, Any]] = []
    try:
        content = tpath.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    for line in content.splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(ev, dict):
            events.append(ev)
    return events


def chat_role(payload: dict[str, Any]) -> str:
    """Determina il ruolo dal primo USER_INPUT nel transcript: reviewer | developer | unknown."""
    for ev in _read_transcript_events(payload):
        if ev.get("type") == "USER_INPUT":
            content = ev.get("content")
            if not str(content or "").strip():
                return "unknown"
            return "reviewer" if is_reviewer_first_message(content) else "developer"
    return "unknown"


def is_reviewer_chat(payload: dict[str, Any]) -> bool:
    """Verifica se la chat e' iniziata con RUOLO REVISORE (dal primo USER_INPUT reale)."""
    return chat_role(payload) == "reviewer"


def model_level_from_name(raw_model: str, allow_bare_level: bool = False) -> str | None:
    """Estrae il livello normalizzato da nomi modello reali (es. gemini-4-hydrogen-high)."""
    low = (raw_model or "").strip().lower()
    if not low or low in ("auto", "inherit", "pro"):
        return None
    if not allow_bare_level and not _MODEL_FAMILY_PREFIX_RE.match(low):
        return None
    if allow_bare_level and low not in MODEL_RANK and not _MODEL_FAMILY_PREFIX_RE.match(low):
        return None
    matched = [tok for tok, pat in _MODEL_TOKEN_PATTERNS if pat.search(low)]
    if not matched:
        return None
    ranks = {MODEL_RANK[tok] for tok in matched}
    if len(ranks) > 1:
        return None
    return matched[0]


def effective_chat_model(payload: dict[str, Any]) -> str:
    """Determina il nome modello effettivo della chat (modelName o ultimo PLANNER_RESPONSE)."""
    raw = str(payload.get("modelName") or "").strip()
    if raw and raw.lower() != "auto":
        return raw
    latest = ""
    for ev in _read_transcript_events(payload):
        if ev.get("type") == "PLANNER_RESPONSE" and ev.get("model"):
            latest = str(ev.get("model")).strip()
    return latest or raw


def _delegation_text(args: dict[str, Any], root: Path | None = None) -> str:
    parts = [
        str(args.get(k) or "")
        for k in ("Role", "Prompt", "TypeName", "Description", "Script", "brief", "name")
    ]
    raw_script_path = _clean_path_str(str(args.get("ScriptPath") or ""))
    if raw_script_path:
        p = Path(raw_script_path)
        if not p.is_absolute() and root is not None:
            p = root / p
        try:
            if p.is_file():
                with p.open("r", encoding="utf-8", errors="replace") as fh:
                    parts.append(fh.read(512 * 1024))
        except OSError:
            pass
    return " ".join(parts)


def is_audit_delegation(args: dict[str, Any], root: Path | None = None) -> bool:
    """Ritorna True solo per chiamate di verifica/audit (COM-21, sicurezza, revisione)."""
    return bool(_AUDIT_CALL_RE.search(_delegation_text(args, root)))


def requires_xhigh_for_call(args: dict[str, Any], root: Path | None = None) -> bool:
    """Ritorna True se gli argomenti della chiamata riguardano aree critiche (XHigh)."""
    return bool(_CRITICAL_AUDIT_RE.search(_delegation_text(args, root)))


def workspace_root(payload: dict[str, Any]) -> Path:
    """Ricava la radice del workspace dal payload hook."""
    ws = payload.get("workspacePaths")
    if isinstance(ws, list) and ws and str(ws[0]).strip():
        return Path(str(ws[0]).strip())
    cwd = str(payload.get("cwd") or "").strip()
    if cwd:
        return Path(cwd)
    return Path(__file__).resolve().parent.parent


def _clean_path_str(raw_path: str) -> str:
    text = str(raw_path or "").strip().strip('"')
    if text.startswith("\\\\?\\UNC\\"):
        text = "\\\\" + text[8:]
    elif text.startswith("\\\\?\\"):
        text = text[4:]
    return text


def resolve_rel_path(raw_path: str, root: Path) -> tuple[str | None, bool]:
    """Risolve un percorso rispetto al workspace: (rel_posix_lower, inside_workspace)."""
    cleaned = _clean_path_str(raw_path)
    if not cleaned:
        return None, False
    root_res = Path(os.path.normpath(os.path.realpath(str(root))))
    p = Path(cleaned)
    if not p.is_absolute():
        p = root_res / p
    p_res = Path(os.path.normpath(os.path.realpath(str(p))))
    try:
        rel = p_res.relative_to(root_res)
        return rel.as_posix().lower(), True
    except ValueError:
        return p_res.as_posix().lower(), False


def is_reviewer_area(rel_path: str | None, inside_workspace: bool) -> bool:
    """Ritorna True se il percorso ricade nelle sole aree scrivibili dal revisore."""
    if not inside_workspace or not rel_path:
        return False
    norm = rel_path.lower().strip("/") + "/"
    return any(norm.startswith(prefix) for prefix in _REVIEWER_PREFIXES)


def is_chat_scratch_path(raw_path: str, payload: dict[str, Any]) -> bool:
    """Ritorna True solo se il percorso ricade in artifactDirectoryPath/scratch/ (mai nel repo)."""
    artifact_raw = str(payload.get("artifactDirectoryPath") or "").strip()
    if not artifact_raw:
        return False
    cleaned = _clean_path_str(raw_path)
    if not cleaned:
        return False
    root = workspace_root(payload)
    _rel, inside_ws = resolve_rel_path(cleaned, root)
    if inside_ws:
        return False
    scratch_root = Path(os.path.normpath(os.path.realpath(str(Path(artifact_raw) / "scratch"))))
    target_path = Path(cleaned)
    if not target_path.is_absolute():
        target_path = Path(os.path.normpath(os.path.realpath(str(root)))) / target_path
    target_res = Path(os.path.normpath(os.path.realpath(str(target_path))))
    if target_res == scratch_root:
        return False
    try:
        target_res.relative_to(scratch_root)
        return True
    except ValueError:
        return False


def path_matches_targets(raw_path: str, targets: list[str], root: Path) -> bool:
    """Controlla se il percorso bersaglio e' compreso nell'elenco esplicito di AUTORIZZO."""
    rel, inside = resolve_rel_path(raw_path, root)
    if not rel:
        return False
    target_basename = Path(rel).name
    for tok in targets:
        raw_tok = _clean_path_str(tok).replace("\\", "/")
        if not raw_tok:
            continue
        is_dir_token = raw_tok.endswith("/")
        tok_for_resolve = raw_tok[2:] if raw_tok.startswith("./") else raw_tok
        tok_rel, tok_inside = resolve_rel_path(tok_for_resolve, root)
        if not tok_rel:
            continue
        if not is_dir_token and tok_rel == rel and tok_inside == inside:
            return True
        if is_dir_token and tok_inside == inside:
            if inside and tok_rel == ".":
                return True
            prefix = tok_rel.rstrip("/") + "/"
            if (inside or len(prefix) > 3) and (rel + "/").startswith(prefix):
                return True
        if not is_dir_token and "/" not in tok_for_resolve and inside and target_basename == tok_for_resolve.lower():
            return True
    return False
