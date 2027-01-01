"""Test fail-closed di dev/verifica_audit_subagent.py su run_workflow e swarm."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dev import verifica_audit_subagent as checker  # noqa: E402


def _write_jsonl(path: Path, events: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(ev) for ev in events) + "\n", encoding="utf-8")
    return path


def _read_pair(target: Path, total: int, call_id: str) -> tuple[dict, dict]:
    return (
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-4-hydrogen-xhigh",
            "tool_calls": [{"id": call_id, "name": "read_file", "args": {"Path": str(target)}}],
        },
        {
            "type": "GENERIC",
            "call_id": call_id,
            "content": f"Showing lines 1-{total} of {total}\n" + ("x\n" * total),
        },
    )


def test_run_workflow_and_swarm_mark_audit_invalid_fail_closed(tmp_path: Path) -> None:
    target = tmp_path / "sample.py"
    target.write_text("x = 1\n" * 5, encoding="utf-8")
    c_read, r_read = _read_pair(target, 5, "r1")

    for delegation_tool, args in (
        ("run_workflow", {"Description": "Audit parallelo", "Script": "pass"}),
        ("swarm", {"action": "add", "name": "revisore", "brief": "Controlla"}),
    ):
        events = [
            c_read,
            r_read,
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-hydrogen-xhigh",
                "tool_calls": [{"id": "d1", "name": delegation_tool, "args": args}],
            },
            {"type": "GENERIC", "call_id": "d1", "content": "ok"},
        ]
        tpath = _write_jsonl(tmp_path / f"{delegation_tool}_transcript_full.jsonl", events)
        res = checker.inspect_transcript(
            tpath,
            min_model="high",
            expected_files=[str(target)],
            project_root=tmp_path,
        )
        assert res["valid"] is False
        assert delegation_tool in res["unverified_delegation_tools"]
        assert any(delegation_tool in reason for reason in res["reasons"])


def test_child_subagent_using_run_workflow_invalidates_parent_audit(tmp_path: Path) -> None:
    target = tmp_path / "sample.py"
    target.write_text("x = 1\n" * 4, encoding="utf-8")
    parent_id = "11111111-1111-1111-1111-111111111111"
    child_id = "22222222-2222-2222-2222-222222222222"

    def _log_path(cid: str) -> Path:
        p = tmp_path / cid / ".system_generated" / "logs" / "transcript_full.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    _write_jsonl(
        _log_path(child_id),
        [
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-hydrogen-xhigh",
                "tool_calls": [{"id": "w1", "name": "run_workflow", "args": {"Description": "fanout"}}],
            },
            {"type": "GENERIC", "call_id": "w1", "content": "done"},
        ],
    )
    c_read, r_read = _read_pair(target, 4, "r1")
    parent_log = _write_jsonl(
        _log_path(parent_id),
        [
            c_read,
            r_read,
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-hydrogen-xhigh",
                "tool_calls": [{"id": "s1", "name": "invoke_subagent", "args": {}}],
            },
            {"type": "GENERIC", "call_id": "s1", "content": json.dumps({"conversationId": child_id})},
        ],
    )
    res = checker.inspect_transcript(
        parent_log,
        min_model="high",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res["valid"] is False
    assert any("run_workflow" in reason for reason in res["reasons"])
