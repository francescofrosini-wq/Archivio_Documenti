"""Test automatici per dev/verifica_audit_subagent.py (percorsi validi, bypass e fallimenti)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dev import verifica_audit_subagent as checker  # noqa: E402


def _write_jsonl(path: Path, events: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(ev) for ev in events) + "\n", encoding="utf-8")
    return path


def _read_event(
    file_path: str,
    start: int = 1,
    end: int = 10,
    total: int = 10,
    call_id: str | None = None,
    **extra_args,
) -> tuple[dict, dict]:
    args = {"Path": file_path, **extra_args}
    tc: dict = {"name": "read_file", "args": args}
    resp: dict = {
        "type": "GENERIC",
        "content": f"Showing lines {start}-{end} of {total}\nline content",
    }
    if call_id is not None:
        tc["id"] = call_id
        resp["call_id"] = call_id
    call = {
        "type": "PLANNER_RESPONSE",
        "model": "gemini-helium-xhigh",
        "tool_calls": [tc],
    }
    return call, resp


def test_valid_xhigh_full_read_ignores_truncated_fields_flag(tmp_path: Path) -> None:
    target = tmp_path / "sample.py"
    target.write_text("\n".join(f"line {i}" for i in range(50)), encoding="utf-8")
    call, resp = _read_event(str(target), 1, 50, 50)
    resp["truncated_fields"] = ["content"]
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", [call, resp])
    res = checker.inspect_transcript(tpath, min_model="xhigh", expected_files=[str(target)], project_root=tmp_path)
    assert res["valid"] is True
    assert res["missing_files"] == []
    assert res["partial_expected"] == []


def test_invalid_low_model_detected(tmp_path: Path) -> None:
    target = tmp_path / "sample.py"
    target.write_text("x = 1\n" * 20, encoding="utf-8")
    call, resp = _read_event(str(target), 1, 20, 20)
    call["model"] = "gemini-helium-low"
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", [call, resp])
    res = checker.inspect_transcript(tpath, min_model="xhigh", expected_files=[str(target)], project_root=tmp_path)
    assert res["valid"] is False
    assert "gemini-helium-low" in res["insufficient_models"]


def test_invalid_mixed_models_not_masked_by_majority(tmp_path: Path) -> None:
    target = tmp_path / "sample.py"
    target.write_text("x = 1\n" * 20, encoding="utf-8")
    c1, r1 = _read_event(str(target), 1, 10, 20)
    c2, r2 = _read_event(str(target), 11, 20, 20)
    c2["model"] = "gemini-helium-low"
    c3, r3 = _read_event(str(target), 1, 20, 20)
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", [c1, r1, c2, r2, c3, r3])
    res = checker.inspect_transcript(tpath, min_model="xhigh", expected_files=[str(target)], project_root=tmp_path)
    assert res["valid"] is False
    assert "gemini-helium-low" in res["insufficient_models"]


def test_model_level_rejects_ambiguous_and_bare_pro() -> None:
    assert checker.model_level_from_name("fallback-xhigh-to-low") is None
    assert checker.model_level_from_name("xhigh-downgraded-low") is None
    assert checker.model_level_from_name("pro") is None
    assert checker.model_level_from_name("gemini-pro-high") == "high"
    assert checker.model_level_from_name("gemini-flash-lite") == "flash-lite"
    assert checker.model_meets_minimum("gemini-helium-xhigh", "xhigh") is True
    assert checker.model_meets_minimum("fallback-xhigh-to-low", "high") is False
    assert checker.model_meets_minimum("pro", "high") is False


def test_invalid_line_gap_and_truncated_output(tmp_path: Path) -> None:
    target_a = tmp_path / "a.py"
    target_b = tmp_path / "b.py"
    target_a.write_text("a\n" * 100, encoding="utf-8")
    target_b.write_text("b\n" * 100, encoding="utf-8")
    c1, r1 = _read_event(str(target_a), 1, 40, 100)
    c2, r2 = _read_event(str(target_a), 60, 100, 100)
    c3, r3 = _read_event(str(target_b), 1, 100, 100)
    r3["content"] += "\nPartial read (lines 1-90 of 100)"
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", [c1, r1, c2, r2, c3, r3])
    res = checker.inspect_transcript(
        tpath,
        min_model="high",
        expected_files=[str(target_a), str(target_b)],
        project_root=tmp_path,
    )
    assert res["valid"] is False
    assert set(res["partial_expected"]) == {str(target_a), str(target_b)}


def test_invalid_byte_offset_marked_partial(tmp_path: Path) -> None:
    target = tmp_path / "big.md"
    target.write_text("x\n" * 50, encoding="utf-8")
    c1, r1 = _read_event(str(target), 1, 50, 50, ByteOffset=46080)
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", [c1, r1])
    res = checker.inspect_transcript(tpath, min_model="high", expected_files=[str(target)], project_root=tmp_path)
    assert res["valid"] is False
    assert str(target) in res["partial_expected"]


def test_valid_contiguous_chunks_double_quoted_windows_case_mismatch(tmp_path: Path) -> None:
    target_dir = tmp_path / "backend"
    target_dir.mkdir()
    target = target_dir / "config.py"
    target.write_text("x = 1\n" * 100, encoding="utf-8")
    raw_windows = json.dumps(str(tmp_path / "BACKEND" / "config.py"))
    c1, r1 = _read_event(raw_windows, 1, 50, 100)
    c2, r2 = _read_event(raw_windows, 51, 100, 100)
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", [c1, r1, c2, r2])
    res = checker.inspect_transcript(tpath, min_model="high", expected_files=["backend/config.py"], project_root=tmp_path)
    assert res["valid"] is True


def test_invalid_run_command_does_not_count_as_read_file(tmp_path: Path) -> None:
    events = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [{"name": "run_command", "args": {"CommandLine": "Get-Content backend/config.py"}}],
        },
        {"type": "GENERIC", "content": "The tool's output was truncated due to being too long."},
    ]
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", events)
    res = checker.inspect_transcript(tpath, min_model="xhigh", expected_files=["backend/config.py"], project_root=PROJECT_ROOT)
    assert res["valid"] is False
    assert res["missing_files"] == ["backend/config.py"]


def test_invalid_malformed_json_and_non_dict_line(tmp_path: Path) -> None:
    target = tmp_path / "ok.py"
    target.write_text("x = 1\n" * 5, encoding="utf-8")
    c1, r1 = _read_event(str(target), 1, 5, 5)
    tpath = tmp_path / "transcript_full.jsonl"
    tpath.write_text(
        json.dumps(c1) + "\n{broken json\n[]\n" + json.dumps(r1) + "\n",
        encoding="utf-8",
    )
    res = checker.inspect_transcript(tpath, min_model="high", expected_files=[str(target)], project_root=tmp_path)
    assert res["valid"] is False
    assert res["malformed_lines"] == 2


def test_parallel_correlation_by_id_out_of_order_and_fifo_ambiguity(tmp_path: Path) -> None:
    fa = tmp_path / "a.py"
    fb = tmp_path / "b.py"
    fa.write_text("a\n" * 10, encoding="utf-8")
    fb.write_text("b\n" * 20, encoding="utf-8")

    # Corretto con id fuori ordine
    events_ok = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [
                {"id": "c1", "name": "read_file", "args": {"Path": str(fa)}},
                {"id": "c2", "name": "read_file", "args": {"Path": str(fb)}},
            ],
        },
        {"type": "GENERIC", "call_id": "c2", "content": "Showing lines 1-20 of 20\nb"},
        {"type": "GENERIC", "call_id": "c1", "content": "Showing lines 1-10 of 10\na"},
    ]
    res_ok = checker.inspect_transcript(
        _write_jsonl(tmp_path / "ok.jsonl", events_ok),
        min_model="xhigh",
        expected_files=[str(fa), str(fb)],
        project_root=tmp_path,
    )
    assert res_ok["valid"] is True

    # Senza ID e con 2 chiamate in volo -> fail-closed
    events_amb = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [
                {"name": "read_file", "args": {"Path": str(fa)}},
                {"name": "read_file", "args": {"Path": str(fb)}},
            ],
        },
        {"type": "GENERIC", "content": "Showing lines 1-20 of 20\nb"},
        {"type": "GENERIC", "content": "Showing lines 1-10 of 10\na"},
    ]
    res_amb = checker.inspect_transcript(
        _write_jsonl(tmp_path / "amb.jsonl", events_amb),
        min_model="xhigh",
        expected_files=[str(fa), str(fb)],
        project_root=tmp_path,
    )
    assert res_amb["valid"] is False
    assert res_amb["correlation_errors"] >= 1


def test_fake_showing_lines_inside_content_and_tool_error(tmp_path: Path) -> None:
    target = tmp_path / "fake.py"
    target.write_text("x\n" * 10, encoding="utf-8")
    events = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [{"id": "e1", "name": "read_file", "args": {"Path": str(target)}}],
        },
        {
            "type": "GENERIC",
            "call_id": "e1",
            "content": "Encountered error in tool execution: file does not exist\nShowing lines 1-10 of 10",
        },
    ]
    res = checker.inspect_transcript(
        _write_jsonl(tmp_path / "err.jsonl", events),
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res["valid"] is False
    assert str(target) in res["failed_expected"]


def test_showing_lines_not_anchored_is_ignored(tmp_path: Path) -> None:
    target = tmp_path / "body.py"
    target.write_text("x\n" * 10, encoding="utf-8")
    events = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [{"id": "h1", "name": "read_file", "args": {"Path": str(target)}}],
        },
        {
            "type": "GENERIC",
            "call_id": "h1",
            "content": "line 1\nline 2\nline 3\nline 4\nShowing lines 1-10 of 10",
        },
    ]
    res = checker.inspect_transcript(
        _write_jsonl(tmp_path / "unanchored.jsonl", events),
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res["valid"] is False
    assert str(target) in res["missing_files"]


def test_ranges_cover_file_inverted_range_does_not_crash() -> None:
    assert checker._ranges_cover_file([(10, 5)], 10) is False
    assert checker._ranges_cover_file([], 0) is True


def test_file_grown_after_read_detected(tmp_path: Path) -> None:
    target = tmp_path / "grown.py"
    target.write_text("line\n" * 20, encoding="utf-8")
    c1, r1 = _read_event(str(target), 1, 10, 10)
    res = checker.inspect_transcript(
        _write_jsonl(tmp_path / "grown.jsonl", [c1, r1]),
        min_model="high",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res["valid"] is False
    assert str(target) in res["grown_expected"]


def test_child_and_grandchild_subagent_low_model_and_missing_fail_closed(tmp_path: Path) -> None:
    target = tmp_path / "a.py"
    target.write_text("a\n" * 5, encoding="utf-8")
    parent_id = "11111111-1111-1111-1111-111111111111"
    child_id = "22222222-2222-2222-2222-222222222222"
    grand_id = "33333333-3333-3333-3333-333333333333"

    def _log(conv_id: str) -> Path:
        p = tmp_path / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    # Nipote su modello low -> deve invalidare il padre
    _write_jsonl(
        _log(grand_id),
        [{"type": "PLANNER_RESPONSE", "model": "gemini-helium-low", "tool_calls": []}],
    )
    _write_jsonl(
        _log(child_id),
        [
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-helium-xhigh",
                "tool_calls": [{"id": "s2", "name": "invoke_subagent", "args": {}}],
            },
            {"type": "GENERIC", "call_id": "s2", "content": json.dumps({"conversationId": grand_id})},
        ],
    )
    c_read, r_read = _read_event(str(target), 1, 5, 5, call_id="r1")
    parent_path = _write_jsonl(
        _log(parent_id),
        [
            c_read,
            r_read,
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-helium-xhigh",
                "tool_calls": [{"id": "s1", "name": "invoke_subagent", "args": {}}],
            },
            {"type": "GENERIC", "call_id": "s1", "content": json.dumps({"conversationId": child_id})},
        ],
    )
    res = checker.inspect_transcript(parent_path, min_model="xhigh", expected_files=[str(target)], project_root=tmp_path)
    assert res["valid"] is False
    assert any("nipoti" in r or "figli" in r for r in res["reasons"])

    # Figlio mancante -> fail-closed
    missing_id = "44444444-4444-4444-4444-444444444444"
    parent_missing = _write_jsonl(
        _log("55555555-5555-5555-5555-555555555555"),
        [
            c_read,
            r_read,
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-helium-xhigh",
                "tool_calls": [{"id": "s3", "name": "invoke_subagent", "args": {}}],
            },
            {"type": "GENERIC", "call_id": "s3", "content": json.dumps({"conversationId": missing_id})},
        ],
    )
    res_miss = checker.inspect_transcript(
        parent_missing, min_model="xhigh", expected_files=[str(target)], project_root=tmp_path
    )
    assert res_miss["valid"] is False


def test_git_diff_includes_working_tree_untracked_and_rejects_option_injection(tmp_path: Path) -> None:
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=str(tmp_path), check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(tmp_path), check=True)
    (tmp_path / "base.txt").write_text("v1\n", encoding="utf-8")
    (tmp_path / "deleted.txt").write_text("del\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(tmp_path), check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(tmp_path), check=True, capture_output=True)

    (tmp_path / "base.txt").write_text("v2\n", encoding="utf-8")
    (tmp_path / "deleted.txt").unlink()
    (tmp_path / "nuovo_è.txt").write_text("new\n", encoding="utf-8")

    files = checker._collect_git_diff_files("HEAD", tmp_path, include_working_tree=True)
    assert "base.txt" in files
    assert "nuovo_è.txt" in files
    assert "deleted.txt" not in files

    with pytest.raises(RuntimeError):
        checker._collect_git_diff_files("--stat", tmp_path)


def test_prefers_non_empty_transcript_full_when_available(tmp_path: Path) -> None:
    target = tmp_path / "config.py"
    target.write_text("x = 1\n" * 10, encoding="utf-8")
    call, resp = _read_event(str(target), 1, 10, 10)
    _write_jsonl(tmp_path / "transcript.jsonl", [call, resp])
    (tmp_path / "transcript_full.jsonl").write_text("", encoding="utf-8")
    res_empty_full = checker.inspect_transcript(
        tmp_path / "transcript.jsonl",
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res_empty_full["is_full_log"] is False
    assert res_empty_full["valid"] is True

    _write_jsonl(tmp_path / "transcript_full.jsonl", [call, resp])
    res_full = checker.inspect_transcript(
        tmp_path / "transcript.jsonl",
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res_full["is_full_log"] is True
    assert res_full["valid"] is True


def test_invalid_empty_transcript_and_empty_expected_files(tmp_path: Path) -> None:
    tpath = _write_jsonl(tmp_path / "transcript_full.jsonl", [])
    res = checker.inspect_transcript(tpath, min_model="high", expected_files=["backend/config.py"], project_root=PROJECT_ROOT)
    assert res["valid"] is False
    assert res["planner_events"] == 0
    with pytest.raises(RuntimeError):
        checker.inspect_transcript(tpath, min_model="high", expected_files=[], project_root=PROJECT_ROOT)


def test_cli_json_error_and_permission_error_message(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    rc = checker.main([str(tmp_path / "non_esiste.jsonl"), "--min-model", "high", "--expected-files", "a.py", "--json"])
    assert rc == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["valid"] is False
    assert "non trovato" in payload["error"]

    tpath = _write_jsonl(tmp_path / "locked.jsonl", [])

    def _deny(*_args, **_kwargs):
        raise PermissionError("Accesso negato")

    monkeypatch.setattr(Path, "read_text", _deny)
    with pytest.raises(PermissionError, match="Accesso negato al transcript"):
        checker.inspect_transcript(tpath, min_model="high", expected_files=["a.py"], project_root=tmp_path)


def test_cli_rejects_low_min_model_for_com21(tmp_path: Path) -> None:
    tpath = _write_jsonl(tmp_path / "t.jsonl", [])
    with pytest.raises(SystemExit) as exc_info:
        checker.main([str(tpath), "--min-model", "low", "--expected-files", "a.py"])
    assert exc_info.value.code == 2


def test_normalize_path_key_strips_extended_windows_prefix(tmp_path: Path) -> None:
    target = tmp_path / "sub.py"
    target.write_text("x=1\n", encoding="utf-8")
    ext_path = f"\\\\?\\{target}"
    assert checker.normalize_path_key(ext_path) == checker.normalize_path_key(str(target))


def test_duplicate_id_pending_eof_and_mixed_id_fail_closed(tmp_path: Path) -> None:
    target = tmp_path / "a.py"
    target.write_text("a\n" * 5, encoding="utf-8")

    # 1) ID duplicato in volo -> fail-closed
    events_dup = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [
                {"id": "dup", "name": "invoke_subagent", "args": {}},
                {"id": "dup", "name": "read_file", "args": {"Path": str(target)}},
            ],
        },
        {"type": "GENERIC", "call_id": "dup", "content": "Showing lines 1-5 of 5\na"},
    ]
    res_dup = checker.inspect_transcript(
        _write_jsonl(tmp_path / "dup.jsonl", events_dup),
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res_dup["valid"] is False
    assert res_dup["correlation_errors"] >= 1

    # 2) Chiamata appesa a EOF senza GENERIC -> fail-closed
    events_eof = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [
                {"id": "r1", "name": "read_file", "args": {"Path": str(target)}},
                {"id": "s1", "name": "invoke_subagent", "args": {}},
            ],
        },
        {"type": "GENERIC", "call_id": "r1", "content": "Showing lines 1-5 of 5\na"},
    ]
    res_eof = checker.inspect_transcript(
        _write_jsonl(tmp_path / "eof.jsonl", events_eof),
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res_eof["valid"] is False
    assert res_eof["correlation_errors"] >= 1

    # 3) Misto ID + senza ID in volo -> fail-closed
    events_mix = [
        {
            "type": "PLANNER_RESPONSE",
            "model": "gemini-helium-xhigh",
            "tool_calls": [
                {"id": "id1", "name": "invoke_subagent", "args": {}},
                {"name": "read_file", "args": {"Path": str(target)}},
            ],
        },
        {"type": "GENERIC", "content": "Showing lines 1-5 of 5\na"},
    ]
    res_mix = checker.inspect_transcript(
        _write_jsonl(tmp_path / "mix.jsonl", events_mix),
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res_mix["valid"] is False
    assert res_mix["correlation_errors"] >= 1


def test_source_body_mentioning_truncation_markers_does_not_false_positive(tmp_path: Path) -> None:
    target = tmp_path / "verifier_copy.py"
    target.write_text(
        "\n".join(
            [
                '"""Docstring linea 1."""',
                "L2 = 1",
                "L3 = 2",
                "L4 = 3",
                "L5 = 4",
                'PAT1 = "The tool\'s output was truncated due to size."',
                'PAT2 = "Content truncated by byte limit"',
                "L8 = 7",
                "L9 = 8",
                "L10 = 9",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    body = target.read_text(encoding="utf-8")
    # Conferma che i marker nel corpo matchano davvero la regex (test non placebo!)
    assert checker._TRUNCATED_CONTENT_RE.search(body) is not None
    call = {
        "type": "PLANNER_RESPONSE",
        "model": "gemini-helium-xhigh",
        "tool_calls": [{"id": "r1", "name": "read_file", "args": {"Path": str(target)}}],
    }
    resp = {
        "type": "GENERIC",
        "call_id": "r1",
        "content": "Created At: x\nCompleted At: y\n\nShowing lines 1-10 of 10\n" + body,
    }
    res = checker.inspect_transcript(
        _write_jsonl(tmp_path / "self.jsonl", [call, resp]),
        min_model="xhigh",
        expected_files=[str(target)],
        project_root=tmp_path,
    )
    assert res["valid"] is True
    assert res["partial_expected"] == []


def test_unicode_separator_and_resolve_permission_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    target = tmp_path / "uni.py"
    target.write_text("a\u2028b\nc\n", encoding="utf-8")
    assert checker._count_disk_lines(str(target), tmp_path) == 2

    compact = _write_jsonl(tmp_path / "transcript.jsonl", [])
    _write_jsonl(tmp_path / "transcript_full.jsonl", [{"type": "PLANNER_RESPONSE"}])

    real_os_stat = os.stat

    def _deny_os_stat(path, *args, **kwargs):
        if Path(path).name == "transcript_full.jsonl":
            raise PermissionError(13, "Access denied", str(path))
        return real_os_stat(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", _deny_os_stat)
    with pytest.raises(PermissionError, match="Accesso negato"):
        checker._resolve_transcript_path(compact)
