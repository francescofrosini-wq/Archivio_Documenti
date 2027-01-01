"""Controllo deterministico anti-aggiramento del pre-commit per PreToolUse."""

from __future__ import annotations

import re
from pathlib import Path

from shell_guard import (
    _GIT_OPTS_WITH_ARG,
    _PS_EXECUTABLES,
    _extract_cmd_inner,
    _extract_powershell_inner,
    _split_shell_segments,
    _tokenize_segment,
)

_COMMIT_VAL_FLAGS = frozenset({
    "-m", "-C", "-c", "-F", "-t", "--message", "--reedit-message", "--reuse-message",
    "--template", "--file", "--author", "--date", "--cleanup", "--fixup", "--squash",
    "--trailer", "--pathspec-from-file",
})
_CONFIG_MUTATE_FLAGS = frozenset({
    "--unset", "--unset-all", "--replace-all", "--add", "--remove-section", "--rename-section",
})
_CONFIG_SECTION_OPS = frozenset({
    "--remove-section", "remove-section", "--rename-section", "rename-section",
})
_GIT_CONFIG_ENV_RE = re.compile(
    r"(?:\$env:|\bset\s+|\bexport\s+|\b)GIT_CONFIG_(?:PARAMETERS|COUNT|KEY_\d+)\s*="
    r"|\bset-item\s+env:GIT_CONFIG_(?:PARAMETERS|COUNT|KEY_\d+)\b",
    re.IGNORECASE,
)


def _is_no_verify_flag(tok: str) -> bool:
    low = tok.lower()
    return len(low) >= 6 and "--no-verify".startswith(low)


def _is_hooks_path_kv(raw: str) -> bool:
    return raw.split("=", 1)[0].strip().lower() == "core.hookspath"


def _config_mutates(rest: list[str]) -> bool:
    if any(t.lower() in _CONFIG_MUTATE_FLAGS for t in rest):
        return True
    pos = [t for t in rest if not t.startswith("-")]
    return len(pos) >= 2 or (bool(pos) and pos[0].lower() in {"set", "unset", "rename-section", "remove-section"})


def _git_blocks_commit_guard(args: list[str]) -> bool:
    i, n = 1, len(args)
    while i < n and args[i].startswith("-") and args[i] != "-":
        tok, low = args[i], args[i].lower()
        if (tok == "-c" or low == "--config-env") and i + 1 < n:
            if _is_hooks_path_kv(args[i + 1]):
                return True
            i += 2
            continue
        if (tok.startswith("-c") and len(tok) > 2) or low.startswith("--config-env="):
            val = tok[2:] if tok.startswith("-c") else tok.split("=", 1)[1]
            if _is_hooks_path_kv(val):
                return True
            i += 1
            continue
        i += 2 if low in _GIT_OPTS_WITH_ARG else 1
    if i >= n:
        return False
    sub, rest = args[i].lower(), args[i + 1 :]
    if sub == "commit":
        j = 0
        while j < len(rest) and rest[j] != "--":
            t = rest[j]
            if _is_no_verify_flag(t):
                return True
            if t in _COMMIT_VAL_FLAGS or t.lower() in _COMMIT_VAL_FLAGS:
                j += 2
                continue
            if t.startswith("-") and not t.startswith("--"):
                for ch in t[1:]:
                    if ch == "n":
                        return True
                    if ch in "mCcFt":
                        break
            j += 1
    elif sub == "push":
        end = rest.index("--") if "--" in rest else len(rest)
        return any(_is_no_verify_flag(t) for t in rest[:end])
    elif sub == "config":
        touches = any(t.lower().startswith("core.hookspath") for t in rest) or (
            any(t.lower() in _CONFIG_SECTION_OPS for t in rest)
            and any(t.lower() == "core" for t in rest)
        )
        return touches and _config_mutates(rest)
    return False


def blocks_commit_guard(command_line: str, _depth: int = 0) -> bool:
    """Rileva tentativi di aggirare il controllo pre-commit (--no-verify, -n, core.hooksPath)."""
    if _depth >= 4:
        return True
    for segment, unq in _split_shell_segments(command_line):
        if _GIT_CONFIG_ENV_RE.search(unq):
            return True
        tokens = _tokenize_segment(segment)
        idx = 0
        while idx < len(tokens) and tokens[idx][1] in {"&", ".", "{"}:
            idx += 1
        if idx >= len(tokens):
            continue
        toks = tokens[idx:]
        cmd_name = Path(toks[0][1].lstrip("({$@").rstrip(")").replace("\\", "/")).name.lower()
        if cmd_name in {"cmd", "cmd.exe"}:
            inner = _extract_cmd_inner(toks)
            if inner and blocks_commit_guard(inner, _depth + 1):
                return True
        elif cmd_name in _PS_EXECUTABLES:
            inner, encoded = _extract_powershell_inner(toks)
            if encoded or (inner and blocks_commit_guard(inner, _depth + 1)):
                return True
        elif cmd_name in {"git", "git.exe"} and _git_blocks_commit_guard([t[1] for t in toks]):
            return True
    return False
