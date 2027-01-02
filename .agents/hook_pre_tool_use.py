"""Hook PreToolUse: lucchetti su scritture file, perimetro revisore, deleghe e run_command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hook_common import (
    MODEL_RANK,
    chat_role,
    effective_chat_model,
    is_audit_delegation,
    is_chat_scratch_path,
    is_reviewer_area,
    model_level_from_name,
    parse_autorizzo,
    parse_reduced_audit,
    path_matches_targets,
    read_hook_stdin,
    requires_xhigh_for_call,
    resolve_rel_path,
    workspace_root,
)
from commit_guard import blocks_commit_guard
from shell_guard import inspect_shell_command

WRITE_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "write_to_file",
    "delete_file",
})
DELEGATION_TOOLS = frozenset({"invoke_subagent", "run_workflow", "swarm"})


def _deny(reason: str) -> dict[str, Any]:
    return {"decision": "deny", "reason": reason}


def _allow(reason: str | None = None) -> dict[str, Any]:
    return {"decision": "allow", "reason": reason} if reason else {"decision": "allow"}


def _check_write_tool(payload: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    target = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "").strip()
    if not target:
        return _deny("Scrittura bloccata (fail-closed): percorso file mancante.")
    if is_chat_scratch_path(target, payload):
        return _allow()
    role = chat_role(payload)
    if role == "unknown":
        return _deny(
            "Scrittura bloccata (fail-closed): registro della chat assente, illeggibile o privo del primo messaggio."
        )
    root = workspace_root(payload)
    rel, inside = resolve_rel_path(target, root)
    reviewer = role == "reviewer"
    in_rev_area = is_reviewer_area(rel, inside)

    if reviewer and not in_rev_area:
        return _deny("Ruolo REVISORE: scritture vietate fuori da tests/accettazione/ e docs/revisioni/.")
    if not reviewer and in_rev_area:
        return _deny("Area riservata al revisore esterno: scritture vietate in tests/accettazione/ e docs/revisioni/.")

    auth_ok, targets = parse_autorizzo(payload.get("lastUserInput"))
    if not auth_ok:
        return _deny("Scrittura bloccata: l'ultimo messaggio utente non inizia con una riga esatta AUTORIZZO.")
    if targets is not None and not path_matches_targets(target, targets, root):
        return _deny(f"Scrittura bloccata: '{target}' non e' incluso nell'elenco AUTORIZZO.")
    return _allow()


def _check_delegation_tool(payload: dict[str, Any], tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    root = workspace_root(payload)
    if not is_audit_delegation(args, root=root):
        return _allow()
    required = "xhigh" if requires_xhigh_for_call(args, root=root) else "high"
    required_rank = MODEL_RANK[required]

    chat_model_raw = effective_chat_model(payload)
    chat_level = model_level_from_name(chat_model_raw, allow_bare_level=False)

    requested_raw = ""
    if tool_name == "invoke_subagent":
        requested_raw = str(args.get("Model") or "inherit").strip()
    elif tool_name == "swarm":
        requested_raw = str(args.get("model") or "").strip()

    req_level = chat_level
    if requested_raw and requested_raw.lower() != "inherit":
        req_level = model_level_from_name(requested_raw, allow_bare_level=True)

    chat_ok = chat_level is not None and MODEL_RANK[chat_level] >= required_rank
    req_ok = req_level is not None and MODEL_RANK[req_level] >= required_rank
    if chat_ok and req_ok:
        return _allow()

    lotto = parse_reduced_audit(payload.get("lastUserInput"))
    if lotto:
        return _allow(f"Deroga ACCETTO AUDIT RIDOTTO {lotto} attiva.")

    return _deny(
        f"Delega '{tool_name}' bloccata: livello modello insufficiente per audit/verifica "
        f"(chat='{chat_model_raw or 'ASSENTE'}', richiesto='{requested_raw or 'inherit'}', minimo='{required}')."
    )


def has_obvious_shell_write(command_line: str) -> bool:
    """Rileva scritture/mutazioni evidenti in un comando terminale o Python inline."""
    return inspect_shell_command(str(command_line or ""))[0]


def _explicit_repo_root(payload: dict[str, Any]) -> Path | None:
    ws = payload.get("workspacePaths")
    if isinstance(ws, list) and ws and str(ws[0]).strip():
        return Path(str(ws[0]).strip())
    cwd = str(payload.get("cwd") or "").strip()
    return Path(cwd) if cwd else None


def _check_run_command(payload: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    cmd = str(args.get("CommandLine") or "")
    if blocks_commit_guard(cmd, root=_explicit_repo_root(payload)):
        return _deny(
            "Comando bloccato: vietato aggirare il controllo automatico pre-commit "
            "(--no-verify, -n, core.hooksPath) o eseguire git push su main/master anche con AUTORIZZO."
        )
    has_write, rev_forbidden = inspect_shell_command(cmd)
    role = chat_role(payload)
    if role == "reviewer":
        if has_write or rev_forbidden:
            return _deny("Ruolo REVISORE: vietato modificare file o stato Git dal terminale.")
        return _allow()
    if role == "unknown":
        if has_write or rev_forbidden:
            return _deny("Comando bloccato (fail-closed): registro chat mancante o illeggibile.")
        return _allow()
    if has_write:
        auth_ok, targets = parse_autorizzo(payload.get("lastUserInput"))
        if auth_ok and targets is None:
            return _allow()
        if auth_ok and targets is not None:
            return _deny(
                "Comando bloccato: AUTORIZZO limitato a file specifici non sblocca mutazioni da terminale."
            )
        return _deny(
            "Comando bloccato: scrittura o mutazione da terminale senza riga esatta AUTORIZZO."
        )
    return _allow()


def evaluate_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    """Valuta una chiamata PreToolUse in modo deterministico e fail-closed."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return _deny("Payload PreToolUse senza toolCall valido (fail-closed).")
    tool_name = str(tool_call.get("name") or "").strip().lower()
    raw_args = tool_call.get("args")
    args = raw_args if isinstance(raw_args, dict) else {}

    if tool_name in WRITE_TOOLS:
        return _check_write_tool(payload, args)
    if tool_name in DELEGATION_TOOLS:
        return _check_delegation_tool(payload, tool_name, args)
    if tool_name == "run_command":
        return _check_run_command(payload, args)
    return _allow()


def main() -> int:
    payload, err = read_hook_stdin()
    if payload is None:
        print(json.dumps(_deny(f"PreToolUse fail-closed: {err}"), ensure_ascii=False))
        return 0
    print(json.dumps(evaluate_pre_tool_use(payload), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
