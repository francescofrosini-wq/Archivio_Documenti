"""Controllo deterministico anti-aggiramento del pre-commit e push protetti per PreToolUse."""

from __future__ import annotations

import re
import shutil
import subprocess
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
_PROTECTED_BRANCHES = frozenset({"main", "master"})
_PUSH_VAL_FLAGS = frozenset({
    "--repo", "--receive-pack", "--exec", "--push-option", "-o", "--force-with-lease",
})
_PUSH_BLOCKED_FLAGS = frozenset({"--all", "--mirror"})
_CD_CMDS = frozenset({"cd", "chdir", "sl", "set-location", "pushd", "push-location"})


def _is_push_default_matching_kv(raw: str) -> bool:
    if "=" not in raw:
        return False
    k, v = raw.split("=", 1)
    return k.strip().lower() == "push.default" and v.strip().lower() == "matching"


def _resolve_dir(raw: str, cur_root: Path | None) -> Path | None:
    cleaned = raw.strip().strip("'\"")
    if not cleaned or "$" in cleaned or "%" in cleaned:
        return None
    cand = Path(cleaned)
    return cand if cand.is_absolute() else ((cur_root / cand) if cur_root is not None else cand)


def _extract_cd_target(toks: list[tuple[str, str, bool]], cur_root: Path | None) -> tuple[bool, Path | None]:
    i = 1
    while i < len(toks):
        val = toks[i][1]
        low = val.lower()
        if low in {"/d", "-path", "-literalpath"} or low.startswith("-"):
            i += 1
            continue
        return True, _resolve_dir(val, cur_root)
    return True, None


def _current_branch(repo_dir: Path | None) -> str | None:
    if repo_dir is None or not repo_dir.is_dir():
        return None
    git_exe = shutil.which("git")
    if not git_exe:
        return None
    proc = subprocess.run(
        [git_exe, "-C", str(repo_dir), "symbolic-ref", "--quiet", "--short", "HEAD"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return None
    name = proc.stdout.strip()
    return name or None


def _is_protected_ref(ref: str) -> bool:
    clean = ref.strip().lstrip("+")
    if clean.startswith("refs/heads/"):
        clean = clean[len("refs/heads/") :]
    return clean.lower() in _PROTECTED_BRANCHES


def _push_targets_protected(rest: list[str], repo_dir: Path | None) -> bool:
    end = rest.index("--") if "--" in rest else len(rest)
    tokens = rest[:end]
    positionals: list[str] = []
    delete_mode = False
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        low = tok.lower()
        if _is_no_verify_flag(tok) or low in _PUSH_BLOCKED_FLAGS:
            return True
        if low in {"--delete", "-d"}:
            delete_mode = True
            i += 1
            continue
        if low in _PUSH_VAL_FLAGS:
            i += 2 if (low != "--force-with-lease" and i + 1 < len(tokens)) else 1
            continue
        if "=" in low and low.split("=", 1)[0] in _PUSH_VAL_FLAGS:
            i += 1
            continue
        if tok.startswith("-") and tok != "-":
            if not tok.startswith("--") and "d" in tok[1:]:
                delete_mode = True
            i += 1
            continue
        positionals.append(tok)
        i += 1
    if len(positionals) <= 1:
        branch = _current_branch(repo_dir)
        return branch is None or branch.lower() in _PROTECTED_BRANCHES
    for refspec in positionals[1:]:
        cleaned = refspec.strip().lstrip("+")
        if cleaned == ":":
            return True
        if delete_mode:
            if _is_protected_ref(cleaned):
                return True
            continue
        if ":" in cleaned:
            _src, dst = cleaned.split(":", 1)
            if _is_protected_ref(dst):
                return True
        elif cleaned.upper() == "HEAD":
            branch = _current_branch(repo_dir)
            if branch is None or branch.lower() in _PROTECTED_BRANCHES:
                return True
        elif _is_protected_ref(cleaned):
            return True
    return False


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


def _git_blocks_commit_guard(args: list[str], root: Path | None = None) -> bool:
    i, n = 1, len(args)
    repo_dir = root
    push_matching = False
    while i < n and args[i].startswith("-") and args[i] != "-":
        tok, low = args[i], args[i].lower()
        if tok == "-C" and i + 1 < n:
            repo_dir = _resolve_dir(args[i + 1], repo_dir)
            i += 2
            continue
        if tok.startswith("-C") and len(tok) > 2:
            repo_dir = _resolve_dir(tok[2:], repo_dir)
            i += 1
            continue
        if (tok == "-c" or low == "--config-env") and i + 1 < n:
            if _is_hooks_path_kv(args[i + 1]):
                return True
            if _is_push_default_matching_kv(args[i + 1]):
                push_matching = True
            i += 2
            continue
        if (tok.startswith("-c") and len(tok) > 2) or low.startswith("--config-env="):
            val = tok[2:] if tok.startswith("-c") else tok.split("=", 1)[1]
            if _is_hooks_path_kv(val):
                return True
            if _is_push_default_matching_kv(val):
                push_matching = True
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
        return push_matching or _push_targets_protected(rest, repo_dir)
    elif sub == "config":
        touches = any(t.lower().startswith("core.hookspath") for t in rest) or (
            any(t.lower() in _CONFIG_SECTION_OPS for t in rest)
            and any(t.lower() == "core" for t in rest)
        )
        return touches and _config_mutates(rest)
    return False


def blocks_commit_guard(command_line: str, _depth: int = 0, root: Path | None = None) -> bool:
    """Rileva aggiramenti del pre-commit (--no-verify, -n, core.hooksPath) e push su main/master."""
    if _depth >= 4:
        return True
    cur_root = root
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
        if cmd_name in _CD_CMDS:
            is_cd, new_root = _extract_cd_target(toks, cur_root)
            if is_cd:
                cur_root = new_root
            continue
        if cmd_name in {"cmd", "cmd.exe"}:
            inner = _extract_cmd_inner(toks)
            if inner and blocks_commit_guard(inner, _depth + 1, root=cur_root):
                return True
        elif cmd_name in _PS_EXECUTABLES:
            inner, encoded = _extract_powershell_inner(toks)
            if encoded or (inner and blocks_commit_guard(inner, _depth + 1, root=cur_root)):
                return True
        elif cmd_name in {"git", "git.exe"} and _git_blocks_commit_guard([t[1] for t in toks], root=cur_root):
            return True
    return False
