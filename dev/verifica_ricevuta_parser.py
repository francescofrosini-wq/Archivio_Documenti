"""Parser puro e helper SHA-256 LF per dev/verifica_ricevuta.py (stdlib only)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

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
    ignored_labels: tuple[str, ...] = ()


def norm_path(raw: str) -> str:
    cleaned = raw.strip().strip("`'\"").replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/").lower()


def sha256_lf(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest().lower()


def hash_matches(expected_hex: str, actual_sha64: str) -> bool:
    return actual_sha64.startswith(expected_hex.lower())


def eol_only_mismatch(expected_hex: str, data: bytes) -> bool:
    crlf_data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return hash_matches(expected_hex, hashlib.sha256(crlf_data).hexdigest().lower())


def repo_label_name(header: str) -> str:
    parts = [p.strip() for p in re.split(r"[\\/]+", header.strip().strip("`'\"")) if p.strip()]
    return parts[-1].lower() if parts else ""


def parse_esito_status(esito_raw: str) -> str:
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


def _is_impronte_section_heading(line: str) -> re.Match[str] | None:
    m = _HEADING_RE.match(line)
    if m and len(m.group(1)) >= 2 and "impront" in m.group(2).lower():
        return m
    return None


def extract_impronte(lines: list[str], repo_name_lower: str) -> tuple[dict[str, str], tuple[str, ...]]:
    in_section, section_level, in_fence, fence_char = False, 0, False, ""
    current_repo: str | None = None
    current_label: str | None = None
    entries: dict[str, str] = {}
    ignored_labels: list[str] = []
    for line in lines:
        if not in_section:
            m = _is_impronte_section_heading(line)
            if m is not None:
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
            current_label = stripped[1:].strip()
            current_repo = repo_label_name(current_label)
            continue
        hm = _HASH_LINE_RE.match(stripped)
        if not hm:
            continue
        if current_repo is not None and current_repo != repo_name_lower:
            if current_label and current_label not in ignored_labels:
                ignored_labels.append(current_label)
            continue
        entries[norm_path(hm.group(2))] = hm.group(1).lower()
    return entries, tuple(ignored_labels)


def parse_receipt(rel_path: str, data: bytes, repo_name_lower: str) -> Receipt:
    lines = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").splitlines()
    fname_low = Path(rel_path).name.lower()
    status, replaces = "ALTRO", set()
    for line in lines:
        if _is_impronte_section_heading(line) is not None:
            break
        em = _ESITO_LINE_RE.match(line)
        if em:
            val = em.group(2)
            status = parse_esito_status(val)
            replaces.update(m.group(1).lower() for m in _SOST_INLINE_RE.finditer(val) if m.group(1).lower() != fname_low)
            continue
        rm = _SOST_LINE_RE.match(line)
        if rm:
            replaces.update(c.lower() for c in _MD_FILE_RE.findall(rm.group(1)) if c.lower() != fname_low)
    entries, ignored_labels = extract_impronte(lines, repo_name_lower)
    return Receipt(rel_path, fname_low, status, frozenset(replaces), entries, ignored_labels)
