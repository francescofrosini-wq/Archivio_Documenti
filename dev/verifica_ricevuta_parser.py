"""Parser puro e helper SHA-256 LF per dev/verifica_ricevuta.py (stdlib only)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

_HASH_LINE_RE = re.compile(r"^([0-9a-fA-F]{16,64})\s+(.+?)\s*$")
_ESITO_LINE_RE = re.compile(r"^\s*-\s*\*\*(Esito(?:\s+complessivo|\s+revisore)?):\*\*\s*(.+)$", re.IGNORECASE)
_SOST_LINE_RE = re.compile(r"^\s*-\s*\*\*Sostituisce:\*\*\s*(.+)$", re.IGNORECASE)
_SOST_INLINE_RE = re.compile(
    r"(?:(?P<neg>\bnon\s+(?:\w+\s+){0,3})?)\bsostituisce\b[^.,;)]*?([A-Za-z0-9_.\-]+\.md)",
    re.IGNORECASE,
)
_CR3_SOST_NOTE_RE = re.compile(
    r"\(\s*sostituisce\s+`?[A-Za-z0-9_.\-]+\.md`?(?:\s*,\s*|\s+)ora\s+marcata\s+sospesa\s*\)",
    re.IGNORECASE,
)
_BLOCKING_ESITO_RE = re.compile(
    r"\b(?:sospes[ae]|rosso|giall[ao]|riserv[ae]|bloccant[ei]|bloccat[aoei]|parzial\w*|condizionat[ao]|eccetto|salvo|non)\b",
    re.IGNORECASE,
)
_VERDE_PREFIX_RE = re.compile(r"^\s*(?:🟢\s*)?verde\b", re.IGNORECASE)
_NEG_VERDE_RE = re.compile(r"\bnon\s+(?:[^,.;:()\n]{0,40}\s+)?verde\b", re.IGNORECASE)
_NEG_SOST_RE = re.compile(r"\bnon\s+(?:(?:la|lo|le|li|ne|pi[uù])\s+)?sostituisce\b", re.IGNORECASE)
_SOST_EMPTY_RE = re.compile(r"^\s*(?:nessun[ao]?|none|n/a)\b", re.IGNORECASE)
_EXAMPLE_PAREN_RE = re.compile(r"\(\s*(?:ad\s+)?es\.?[^)]*\)", re.IGNORECASE)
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
    errors: tuple[str, ...] = ()


def norm_path(raw: str) -> str:
    cleaned = raw.strip().strip("`'\"").replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/").lower()


def _strip_bom_norm_lf(data: bytes) -> bytes:
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def sha256_lf(data: bytes) -> str:
    return hashlib.sha256(_strip_bom_norm_lf(data)).hexdigest().lower()


def hash_matches(expected_hex: str, actual_sha64: str) -> bool:
    return actual_sha64.startswith(expected_hex.lower())


def eol_only_mismatch(expected_hex: str, data: bytes) -> bool:
    crlf_data = _strip_bom_norm_lf(data).replace(b"\n", b"\r\n")
    return hash_matches(expected_hex, hashlib.sha256(crlf_data).hexdigest().lower())


def repo_label_name(header: str) -> str:
    parts = [p.strip() for p in re.split(r"[\\/]+", header.strip().strip("`'\"")) if p.strip()]
    return parts[-1].lower() if parts else ""


def _update_fence(line: str, in_fence: bool, fence_char: str, fence_len: int) -> tuple[bool, bool, str, int]:
    fm = _FENCE_RE.match(line)
    if not fm:
        return False, in_fence, fence_char, fence_len
    marker = fm.group(1)
    if not in_fence:
        return True, True, marker[0], len(marker)
    if marker[0] == fence_char and len(marker) >= fence_len:
        return True, False, "", 0
    return False, in_fence, fence_char, fence_len


def parse_esito_status(esito_raw: str) -> str:
    cleaned = re.sub(r"~~.*?~~", "", esito_raw)
    cleaned = re.sub(r"[*]+", "", cleaned)
    cleaned = _CR3_SOST_NOTE_RE.sub("", cleaned)
    norm_emph = re.sub(r"`+", "", cleaned).lower().strip()
    if re.search(r"\bsospesa\b", norm_emph):
        return "SOSPESA"
    if _NEG_VERDE_RE.search(norm_emph) or re.search(r"\brosso\b", norm_emph) or "🔴" in cleaned:
        return "ROSSO"
    if "🟡" in cleaned or _BLOCKING_ESITO_RE.search(norm_emph):
        return "ALTRO"
    if _VERDE_PREFIX_RE.match(norm_emph):
        return "VERDE"
    return "ALTRO"


def _combine_statuses(statuses: list[str]) -> str:
    if not statuses:
        return "ALTRO"
    for blocking in ("ROSSO", "SOSPESA", "ALTRO"):
        if blocking in statuses:
            return blocking
    return "VERDE"


def _extract_replaces_from_sost(val: str, fname_low: str) -> set[str]:
    cleaned = re.sub(r"~~.*?~~", "", val)
    if _SOST_EMPTY_RE.match(re.sub(r"[*`]+", "", cleaned)):
        return set()
    cleaned = _EXAMPLE_PAREN_RE.sub("", cleaned)
    if _NEG_SOST_RE.search(re.sub(r"\s+", " ", cleaned)):
        return set()
    return {c.lower() for c in _MD_FILE_RE.findall(cleaned) if c.lower() != fname_low}


def _extract_replaces_from_esito(val: str, fname_low: str) -> set[str]:
    cleaned = re.sub(r"~~.*?~~", "", val)
    cleaned = re.sub(r"`([A-Za-z0-9_.\-]+\.md)`", r"\1", cleaned)
    cleaned = re.sub(r"`[^`]*`", "", cleaned)
    return {
        m.group(2).lower()
        for m in _SOST_INLINE_RE.finditer(cleaned)
        if not m.group("neg") and m.group(2).lower() != fname_low
    }


def _h1_introduces_impronte_fence(lines: list[str], start_idx: int) -> bool:
    in_fence, fence_char, fence_len = False, "", 0
    for line in lines[start_idx + 1 :]:
        is_fence, in_fence, fence_char, fence_len = _update_fence(line, in_fence, fence_char, fence_len)
        if is_fence:
            continue
        if not in_fence:
            if _HEADING_RE.match(line):
                return False
            continue
        if _HASH_LINE_RE.match(line.strip()):
            return True
    return False


def _is_impronte_section_heading(lines: list[str], idx: int) -> re.Match[str] | None:
    m = _HEADING_RE.match(lines[idx])
    if not m or "impront" not in m.group(2).lower():
        return None
    if len(m.group(1)) >= 2 or _h1_introduces_impronte_fence(lines, idx):
        return m
    return None


def extract_impronte(lines: list[str], repo_name_lower: str) -> tuple[dict[str, str], tuple[str, ...], tuple[str, ...]]:
    in_section, section_level, in_fence, fence_char, fence_len = False, 0, False, "", 0
    current_repo: str | None = None
    current_label: str | None = None
    entries: dict[str, str] = {}
    ignored_labels: list[str] = []
    errors: list[str] = []
    for idx, line in enumerate(lines):
        if not in_section:
            m = _is_impronte_section_heading(lines, idx)
            if m is not None:
                in_section, section_level = True, len(m.group(1))
            continue
        is_fence, in_fence, fence_char, fence_len = _update_fence(line, in_fence, fence_char, fence_len)
        if is_fence:
            if not in_fence:
                current_repo = None
                current_label = None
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
            label = stripped[1:].strip()
            if not label:
                errors.append("Riga '#' vuota nel blocco impronte (possibile etichetta mancante).")
                continue
            current_label = label
            current_repo = repo_label_name(label)
            continue
        hm = _HASH_LINE_RE.match(stripped)
        if not hm:
            continue
        if current_repo is not None and current_repo != repo_name_lower:
            if current_label and current_label not in ignored_labels:
                ignored_labels.append(current_label)
            continue
        norm_p = norm_path(hm.group(2))
        new_hex = hm.group(1).lower()
        prev_hex = entries.get(norm_p)
        if prev_hex is not None:
            if prev_hex.startswith(new_hex) or new_hex.startswith(prev_hex):
                entries[norm_p] = new_hex if len(new_hex) > len(prev_hex) else prev_hex
            else:
                errors.append(
                    f"Impronte duplicate discordanti per '{hm.group(2)}' ({prev_hex[:16]} != {new_hex[:16]})."
                )
        else:
            entries[norm_p] = new_hex
    return entries, tuple(ignored_labels), tuple(errors)


def parse_receipt(rel_path: str, data: bytes, repo_name_lower: str) -> Receipt:
    lines = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").splitlines()
    fname_low = Path(rel_path).name.lower()
    statuses: list[str] = []
    replaces: set[str] = set()
    in_fence, fence_char, fence_len = False, "", 0
    for idx, line in enumerate(lines):
        is_fence, in_fence, fence_char, fence_len = _update_fence(line, in_fence, fence_char, fence_len)
        if is_fence or in_fence:
            continue
        if _is_impronte_section_heading(lines, idx) is not None:
            break
        em = _ESITO_LINE_RE.match(line)
        if em:
            val = em.group(2)
            statuses.append(parse_esito_status(val))
            replaces.update(_extract_replaces_from_esito(val, fname_low))
            continue
        rm = _SOST_LINE_RE.match(line)
        if rm:
            replaces.update(_extract_replaces_from_sost(rm.group(1), fname_low))
    entries, ignored_labels, errors = extract_impronte(lines, repo_name_lower)
    return Receipt(rel_path, fname_low, _combine_statuses(statuses), frozenset(replaces), entries, ignored_labels, errors)


def find_replace_cycle(verde: list[Receipt]) -> list[str] | None:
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


def resolve_receipts(raw: list[Receipt]) -> tuple[list[Receipt], list[str]]:
    by_name: dict[str, list[Receipt]] = {}
    for r in raw:
        by_name.setdefault(r.filename_lower, []).append(r)
    verde = [r for r in raw if r.status == "VERDE"]
    ambiguous: set[str] = set()
    seen_targets: set[str] = set()
    check_queue = [t for r in verde for t in r.replaces]
    while check_queue:
        target = check_queue.pop()
        if target in seen_targets:
            continue
        seen_targets.add(target)
        matches = by_name.get(target, ())
        if len(matches) > 1:
            ambiguous.add(target)
            continue
        for rec in matches:
            if rec.status in ("VERDE", "SOSPESA"):
                check_queue.extend(t for t in rec.replaces if t not in seen_targets)
    if ambiguous:
        return raw, [
            f"[RIFIUTATO] Sostituzione ambigua: '{n}' presente in piu' percorsi ({', '.join(x.path for x in by_name[n])})."
            for n in sorted(ambiguous)
        ]
    cycle = find_replace_cycle(verde)
    if cycle is not None:
        return raw, [f"[RIFIUTATO] Ciclo di sostituzione rilevato tra ricevute VERDE: {' -> '.join(cycle)}."]
    verde_names = {r.filename_lower for r in verde}
    targeted = {t for r in verde for t in r.replaces if t in verde_names}
    queue = [t for r in verde if r.filename_lower not in targeted for t in r.replaces]
    superseded: set[str] = set()
    while queue:
        name = queue.pop()
        if name in superseded:
            continue
        superseded.add(name)
        for rec in by_name.get(name, ()):
            if rec.status in ("VERDE", "SOSPESA"):
                queue.extend(t for t in rec.replaces if t not in superseded)
    receipts = [
        Receipt(r.path, r.filename_lower, "SOSPESA", r.replaces, r.entries, r.ignored_labels, r.errors)
        if (r.filename_lower in superseded and r.status != "SOSPESA")
        else r
        for r in raw
    ]
    return receipts, []
