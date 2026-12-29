"""Only physical line endings separate log records, including valid JSON Lines."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sqt.logs import parse_log


def json_line(level: str, message: str) -> str:
    return json.dumps(
        {"ts": "2026-01-01T12:00:00Z", "level": level,
         "error_type": "FictionalFailure", "message": message},
        ensure_ascii=False,
    )


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029"])
@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_valid_jsonl_error_keeps_unicode_message_and_real_line_numbers(
    separator: str, ending: str, tmp_path: Path, run_sqt,
) -> None:
    info = json_line("INFO", "Fictional start")
    error = json_line("ERROR", "Fictional" + separator + "failure")
    contents = ending.join([info, error, "invalid third record", ""]) + ending
    parsed = parse_log(contents)
    assert parsed.total_lines == 4
    assert parsed.blank_lines == 1
    assert parsed.unrecognized == [3]
    assert len(parsed.events) == 2
    assert parsed.events[1].line_no == 2
    assert parsed.events[1].message == "Fictional" + separator + "failure"
    assert parsed.events[1].raw == error

    path = tmp_path / "fictional.jsonl"
    path.write_bytes(contents.encode("utf-8"))
    code, output, stderr = run_sqt(["triage", str(path), "--format", "json"])
    assert code == 0 and stderr == ""
    report = json.loads(output)
    assert report["error_count"] == 1
    assert report["parsed_lines"] == 2
    assert report["total_lines"] == 4
    assert report["blank_lines"] == 1
    assert report["unrecognized_lines"] == [3]
    assert report["errors_by_type"][0]["type"] == "FictionalFailure"
    assert "No error-level lines in this log." not in report["notes"]


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029"])
def test_jsonl_schema_error_with_unicode_keeps_specific_diagnostic(
    separator: str, tmp_path: Path, run_sqt,
) -> None:
    path = tmp_path / "missing-level.jsonl"
    path.write_text(json.dumps({"message": "Fictional" + separator + "note"},
                               ensure_ascii=False) + "\n", encoding="utf-8")
    code, output, stderr = run_sqt(["triage", str(path)])
    assert code == 2 and output == ""
    assert "JSON lines need a timestamp" in stderr
    assert "not valid" not in stderr


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
@pytest.mark.parametrize("terminated", [False, True])
def test_physical_line_endings_keep_counts_and_do_not_create_a_final_blank(
    ending: str, terminated: bool,
) -> None:
    text = ending.join([json_line("INFO", "first"), "", json_line("ERROR", "second")])
    if terminated:
        text += ending
    parsed = parse_log(text)
    assert parsed.total_lines == 3
    assert parsed.blank_lines == 1
    assert parsed.unrecognized == []
    assert [event.line_no for event in parsed.events] == [1, 3]
    assert [event.level for event in parsed.events] == ["INFO", "ERROR"]


def test_empty_log_has_no_physical_records() -> None:
    parsed = parse_log("")
    assert parsed.total_lines == 0
    assert parsed.blank_lines == 0
    assert parsed.events == []


def test_mixed_line_endings_preserve_blank_and_unrecognized_line_numbers() -> None:
    text = json_line("INFO", "first") + "\r\n\rinvalid third record\n"
    text += json_line("ERROR", "last") + "\r\n\r\n"
    parsed = parse_log(text)
    assert parsed.total_lines == 5
    assert parsed.blank_lines == 2
    assert parsed.unrecognized == [3]
    assert [event.line_no for event in parsed.events] == [1, 4]
