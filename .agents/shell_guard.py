"""Analisi deterministica di comandi terminale (PowerShell, cmd, Git, Python inline) per PreToolUse."""

from __future__ import annotations

import ast
import re
from pathlib import Path

_PS_WRITE_CMD_RE = re.compile(
    r"\b(?:Set-Content|Add-Content|Out-File|Remove-Item|Move-Item|Copy-Item|New-Item|Rename-Item|Clear-Content|Tee-Object)\b",
    re.IGNORECASE,
)
_PS_NET_FILE_WRITE_RE = re.compile(
    r"\[(?:System\.)?IO\.File\]::(?:Write|Append|Delete|Move|Copy)",
    re.IGNORECASE,
)
_SHELL_MUTATE_CMDS = frozenset({
    "del", "erase", "rmdir", "rd", "ren", "rename", "move", "copy",
    "xcopy", "robocopy", "mklink", "rm", "mv", "cp", "ri", "mi", "ni", "rni", "clc",
})
_REDIRECT_WRITE_RE = re.compile(r"(?<![-=<>!&0-9])>>?(?![=&])|(?<![-=<>!])\b[12]>>?(?!&)")
_GIT_OPTS_WITH_ARG = frozenset({
    "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--list-cmds",
})
_GIT_MUTATE_SUBCMDS = frozenset({
    "commit", "push", "pull", "reset", "rebase", "merge", "cherry-pick", "checkout",
    "switch", "clean", "rm", "mv", "apply", "am", "revert", "restore", "add", "init", "clone",
})
_GIT_REV_FORBIDDEN_EXTRA = frozenset({"fetch", "gc", "prune", "repack", "update-ref", "filter-branch"})
_GIT_READONLY_SUBCMDS = frozenset({
    "status", "diff", "log", "show", "ls-remote", "ls-files", "ls-tree", "rev-parse",
    "rev-list", "describe", "cat-file", "grep", "blame", "shortlog", "check-ignore",
    "merge-base", "name-rev", "for-each-ref", "show-ref", "whatchanged", "help", "version",
})
_GIT_BRANCH_MUTATE_FLAGS = frozenset({
    "-d", "-m", "-c", "--delete", "--move", "--copy", "--set-upstream-to", "-u", "--unset-upstream", "--edit-description",
})
_GIT_BRANCH_ARG_FLAGS = frozenset({
    "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--sort", "--format", "--color", "--column", "--abbrev",
})
_PY_EXECUTABLES = frozenset({"python", "python3", "python.exe", "pythonw", "pythonw.exe", "py", "py.exe"})
_PS_EXECUTABLES = frozenset({"powershell", "powershell.exe", "pwsh", "pwsh.exe"})
_PS_ARG_FLAGS = frozenset({"-executionpolicy", "-ep", "-windowstyle", "-w", "-inputformat", "-outputformat", "-version"})
_PY_MUTATE_METHODS = frozenset({
    "write", "write_text", "write_bytes", "writelines", "unlink", "rmdir",
    "rename", "mkdir", "touch", "symlink_to", "hardlink_to",
})
_PY_OS_MUTATE_FUNCS = frozenset({
    "remove", "unlink", "rmdir", "rename", "replace", "mkdir", "makedirs",
    "removedirs", "chmod", "chown", "symlink", "link", "truncate", "system",
})
_PY_SHUTIL_MUTATE_FUNCS = frozenset({"rmtree", "move", "chown"})
_PY_FALLBACK_WRITE_RE = re.compile(
    r"\.write(?:_text|_bytes|lines)?\s*\(|"
    r"open\s*\([^,)]+,\s*(?:mode\s*=\s*)?['\"][^'\"]*[wax+][^'\"]*['\"]|"
    r"\b(?:shutil\.(?:rmtree|move|copy\w*)|os\.(?:remove|unlink|rmdir|rename|replace|system))\b|"
    r"\.(?:unlink|rmdir|rename)\s*\(",
    re.IGNORECASE,
)


def _consume_quoted(text: str, start: int) -> tuple[str, str, int]:
    """Legge una stringa tra apici singoli o doppi, gestendo gli escape piu' comuni."""
    quote = text[start]
    n = len(text)
    unq: list[str] = []
    i = start + 1
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if quote == "'" and ch == "'" and nxt == "'":
            unq.append("'")
            i += 2
            continue
        if quote == '"' and ch in ("\\", "`") and nxt == '"':
            unq.append('"')
            i += 2
            continue
        if ch == quote:
            return text[start : i + 1], "".join(unq), i + 1
        unq.append(ch)
        i += 1
    return text[start:], "".join(unq), n


def _split_shell_segments(command_line: str) -> list[tuple[str, str]]:
    """Divide la riga sui separatori fuori virgolette, restituendo (segmento, testo_non_quotato)."""
    segments: list[tuple[str, str]] = []
    seg_buf: list[str] = []
    unq_buf: list[str] = []
    i, n = 0, len(command_line)
    while i < n:
        ch = command_line[i]
        if ch in ("'", '"'):
            raw_q, _, nxt_i = _consume_quoted(command_line, i)
            seg_buf.append(raw_q)
            unq_buf.append(" " * len(raw_q))
            i = nxt_i
            continue
        if ch in (";", "|", "\n", "\r") or (ch == "&" and (i == 0 or command_line[i - 1] != ">")):
            seg_str = "".join(seg_buf).strip()
            if seg_str:
                segments.append((seg_str, "".join(unq_buf)))
            seg_buf.clear()
            unq_buf.clear()
            nxt = command_line[i + 1] if i + 1 < n else ""
            i += 2 if ch in ("|", "&") and nxt == ch else 1
            continue
        seg_buf.append(ch)
        unq_buf.append(ch)
        i += 1
    seg_str = "".join(seg_buf).strip()
    if seg_str:
        segments.append((seg_str, "".join(unq_buf)))
    return segments


def _tokenize_segment(segment: str) -> list[tuple[str, str, bool]]:
    """Tokenizza un singolo segmento preservando (raw, unquoted, was_quoted)."""
    tokens: list[tuple[str, str, bool]] = []
    raw_buf: list[str] = []
    unq_buf: list[str] = []
    was_quoted = False
    i, n = 0, len(segment)
    while i < n:
        ch = segment[i]
        if ch.isspace():
            if raw_buf:
                tokens.append(("".join(raw_buf), "".join(unq_buf), was_quoted))
                raw_buf.clear()
                unq_buf.clear()
                was_quoted = False
            i += 1
            continue
        if ch in ("'", '"'):
            raw_q, unq_q, nxt_i = _consume_quoted(segment, i)
            raw_buf.append(raw_q)
            unq_buf.append(unq_q)
            was_quoted = True
            i = nxt_i
            continue
        raw_buf.append(ch)
        unq_buf.append(ch)
        i += 1
    if raw_buf:
        tokens.append(("".join(raw_buf), "".join(unq_buf), was_quoted))
    return tokens


def _mode_writes(node: ast.Call, mode_idx: int) -> bool:
    mode_node: ast.AST | None = node.args[mode_idx] if len(node.args) > mode_idx else None
    if mode_node is None:
        for kw in node.keywords:
            if kw.arg == "mode":
                mode_node = kw.value
                break
    if mode_node is None:
        return False
    if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
        return any(ch in mode_node.value for ch in "wax+")
    return True


def _python_code_mutates(code: str) -> bool:
    """Rileva scritture/mutazioni su file in snippet Python tramite AST (con fallback regex)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return bool(_PY_FALLBACK_WRITE_RE.search(code))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "open":
            if _mode_writes(node, 1):
                return True
        elif isinstance(func, ast.Attribute):
            attr = func.attr
            if attr == "open" and _mode_writes(node, 0):
                return True
            if attr in _PY_MUTATE_METHODS:
                return True
            if attr == "replace":
                if isinstance(func.value, ast.Name) and func.value.id == "os":
                    return True
                if len(node.args) + len(node.keywords) == 1 and not isinstance(func.value, ast.Constant):
                    return True
            if isinstance(func.value, ast.Name):
                owner = func.value.id
                if owner == "os" and attr in _PY_OS_MUTATE_FUNCS:
                    return True
                if owner == "shutil" and (attr in _PY_SHUTIL_MUTATE_FUNCS or attr.startswith("copy")):
                    return True
                if owner == "io" and attr == "open" and _mode_writes(node, 1):
                    return True
    return False


def _git_branch_mutates(rest: list[str]) -> tuple[bool, bool]:
    pos: list[str] = []
    skip_next = False
    read_list = False
    for tok in rest:
        if skip_next:
            skip_next = False
            continue
        low = tok.lower()
        if low in _GIT_BRANCH_MUTATE_FLAGS or tok in {"-D", "-M", "-C"} or low.startswith("--set-upstream-to="):
            return True, True
        if low in _GIT_BRANCH_ARG_FLAGS:
            read_list = True
            skip_next = True
            continue
        if any(low.startswith(f + "=") for f in _GIT_BRANCH_ARG_FLAGS) or low in {"-l", "--list"}:
            read_list = True
            continue
        if not tok.startswith("-"):
            pos.append(tok)
    return (True, True) if (pos and not read_list) else (False, False)


def _git_tag_mutates(rest: list[str]) -> tuple[bool, bool]:
    read_flags = {"-l", "--list", "-v", "--verify", "--contains", "--no-contains", "--points-at", "--merged", "--no-merged"}
    has_read = any(t.lower() in read_flags or ("=" in t and t.split("=", 1)[0].lower() in read_flags) for t in rest)
    has_mut = any(t.lower() in {"-d", "--delete", "-a", "-s", "-f", "--force", "-m"} for t in rest)
    pos = [t for t in rest if not t.startswith("-")]
    return (True, True) if (has_mut or (pos and not has_read)) else (False, False)


def _analyze_git_command(args_unquoted: list[str]) -> tuple[bool, bool]:
    """Analizza un comando git saltando le opzioni globali prima del sottocomando."""
    i, n = 1, len(args_unquoted)
    while i < n:
        tok = args_unquoted[i]
        if not tok.startswith("-") or tok == "-":
            break
        low = tok.lower()
        if low in _GIT_OPTS_WITH_ARG:
            i += 2
            continue
        if (low.startswith("-c") and len(tok) > 2) or "=" in low:
            i += 1
            continue
        i += 1
    if i >= n:
        return False, False
    subcmd = args_unquoted[i].lower()
    rest = args_unquoted[i + 1 :]
    if subcmd in _GIT_READONLY_SUBCMDS:
        return False, False
    if subcmd in _GIT_MUTATE_SUBCMDS:
        return True, True
    if subcmd in _GIT_REV_FORBIDDEN_EXTRA:
        return False, True
    if subcmd == "stash":
        return (False, False) if (rest and rest[0].lower() in ("list", "show")) else (True, True)
    if subcmd == "branch":
        return _git_branch_mutates(rest)
    if subcmd == "tag":
        return _git_tag_mutates(rest)
    if subcmd == "remote":
        mut = bool(rest) and rest[0].lower() in {"add", "remove", "rm", "rename", "set-url", "set-head", "set-branches", "prune", "update"}
        return (True, True) if mut else (False, False)
    if subcmd == "config":
        mut = any(t.lower() in {"--unset", "--unset-all", "--replace-all", "--add", "--remove-section", "--rename-section"} for t in rest)
        pos = [t for t in rest if not t.startswith("-")]
        return (True, True) if (mut or len(pos) >= 2) else (False, False)
    return False, True


def _extract_powershell_inner(tokens: list[tuple[str, str, bool]]) -> tuple[str | None, bool]:
    """Estrae eventuale comando interno da powershell/pwsh (-Command/-c) o segnala -EncodedCommand."""
    i, n = 1, len(tokens)
    while i < n:
        low = tokens[i][1].lower()
        if low in {"-encodedcommand", "-ec", "-enc", "-e"}:
            return None, True
        if low in {"-command", "-c"}:
            rest = tokens[i + 1 :]
            if not rest:
                return None, False
            return (rest[0][1] if len(rest) == 1 else " ".join(t[0] for t in rest)), False
        if low in _PS_ARG_FLAGS:
            i += 2
            continue
        if low.startswith("-"):
            i += 1
            continue
        rest = tokens[i:]
        return (rest[0][1] if len(rest) == 1 else " ".join(t[0] for t in rest)), False
    return None, False


def _extract_cmd_inner(tokens: list[tuple[str, str, bool]]) -> str | None:
    for k, (_r, u, _q) in enumerate(tokens[1:], start=1):
        low = u.lower()
        if low in {"/c", "/k"} and k + 1 < len(tokens):
            sub = tokens[k + 1 :]
            return sub[0][1] if len(sub) == 1 else " ".join(t[0] for t in sub)
        if low.startswith(("/c", "/k")) and len(u) > 2:
            tail = " ".join(t[0] for t in tokens[k + 1 :])
            return f"{u[2:]} {tail}".strip()
    return None


def _extract_python_inline(tokens: list[tuple[str, str, bool]]) -> str | None:
    for idx, (_raw, unq, quoted) in enumerate(tokens[1:], start=1):
        if not quoted and unq == "-c" and idx + 1 < len(tokens):
            return tokens[idx + 1][1]
        if not quoted and unq.startswith("-c") and len(unq) > 2:
            return unq[2:]
    return None


def inspect_shell_command(command_line: str, _depth: int = 0) -> tuple[bool, bool]:
    """Analizza un comando terminale: (ha_scritture_evidenti, vietato_al_revisore)."""
    if _depth >= 4:
        return True, True
    has_write = False
    rev_forbidden = False
    for segment, unquoted in _split_shell_segments(command_line):
        if _REDIRECT_WRITE_RE.search(unquoted) or _PS_WRITE_CMD_RE.search(unquoted) or _PS_NET_FILE_WRITE_RE.search(unquoted):
            has_write = True
        tokens = _tokenize_segment(segment)
        if not tokens:
            continue
        if any(not q and (u == "--write" or u.startswith("--write=")) for _, u, q in tokens):
            has_write = True
        idx = 0
        while idx < len(tokens) and tokens[idx][1] in {"&", ".", "{"}:
            idx += 1
        if idx >= len(tokens):
            continue
        toks = tokens[idx:]
        cmd_raw = toks[0][1].lstrip("({$@").rstrip(")")
        cmd_name = Path(cmd_raw.replace("\\", "/")).name.lower()
        if cmd_name in _SHELL_MUTATE_CMDS:
            has_write = True
        elif cmd_name in {"cmd", "cmd.exe"}:
            inner = _extract_cmd_inner(toks)
            if inner:
                w, rf = inspect_shell_command(inner, _depth + 1)
                has_write, rev_forbidden = has_write or w, rev_forbidden or rf
        elif cmd_name in _PS_EXECUTABLES:
            inner, encoded = _extract_powershell_inner(toks)
            if encoded:
                has_write = True
            elif inner:
                w, rf = inspect_shell_command(inner, _depth + 1)
                has_write, rev_forbidden = has_write or w, rev_forbidden or rf
        elif cmd_name in _PY_EXECUTABLES:
            code = _extract_python_inline(toks)
            if code is not None and _python_code_mutates(code):
                has_write = True
        elif cmd_name in {"git", "git.exe"}:
            gw, grf = _analyze_git_command([t[1] for t in toks])
            has_write, rev_forbidden = has_write or gw, rev_forbidden or grf
    return has_write, rev_forbidden or has_write
