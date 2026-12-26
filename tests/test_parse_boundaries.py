"""Range/parser rejection should preserve usable evidence and CLI errors."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sqt.logs import parse_timestamp, triage_file


@pytest.fixture
def rejected_integer():
    previous = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)
    try:
        yield "9" * 641
    finally:
        sys.set_int_max_str_digits(previous)


@pytest.mark.parametrize("timestamp", ["0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-12:00"])
def test_utc_overflow_keeps_error_as_untimed_evidence(
    tmp_path: Path, timestamp: str, run_sqt
) -> None:
    path = tmp_path / "range.log"
    path.write_text(
        f'{timestamp} ERROR error_type=TimeoutError message="fictional timeout"\n', encoding="utf-8"
    )
    code, out, err = run_sqt(["triage", str(path), "--format", "json"])
    assert code == 0 and err == ""
    report = json.loads(out)
    assert report["error_count"] == 1 and report["parsed_lines"] == 1
    assert report["window"] == {"start": None, "end": None}
    assert report["spikes"] == []
    assert any("timestamp" in note.lower() for note in report["notes"])


@pytest.mark.parametrize(
    "timestamp, expected",
    [
        ("0001-01-01T00:00:00Z", datetime.min.replace(tzinfo=UTC)),
        ("9999-12-31T23:59:59.999999Z", datetime.max.replace(tzinfo=UTC)),
        ("2026-12-26T09:00:00-07:00", datetime(2026, 12, 26, 16, tzinfo=UTC)),
    ],
)
def test_valid_utc_boundaries_and_offsets_still_parse(timestamp: str, expected: datetime) -> None:
    assert parse_timestamp(timestamp) == expected


def test_rejected_ticket_integer_is_a_short_input_error(
    tmp_path: Path,
    rejected_integer: str,
    run_sqt,
) -> None:
    path = tmp_path / "ticket.json"
    path.write_text(
        '{"subject":"Fictional issue","unused":' + rejected_integer + "}", encoding="utf-8"
    )
    code, out, err = run_sqt(["ticket2bug", str(path)])
    assert code == 2 and out == "" and err.startswith("sqt:")
    assert "Traceback" not in err and rejected_integer not in err


def test_rejected_json_line_does_not_discard_later_error(
    tmp_path: Path, rejected_integer: str
) -> None:
    path = tmp_path / "mixed.jsonl"
    path.write_text(
        '{"ts":"2026-12-26T09:00:00Z","level":"ERROR","unused":' + rejected_integer + "}\n"
        '{"ts":"2026-12-26T09:01:00Z","level":"ERROR","error_type":"TimeoutError"}\n',
        encoding="utf-8",
    )
    report = triage_file(path)
    assert report.unrecognized_lines == [1]
    assert report.error_count == 1 and report.parsed_lines == 1
    assert report.groups[0].error_type == "TimeoutError"


def test_all_rejected_json_lines_keep_exit_two_contract(
    tmp_path: Path, rejected_integer: str, run_sqt
) -> None:
    path = tmp_path / "unreadable.jsonl"
    path.write_text(
        '{"ts":"2026-12-26T09:00:00Z","level":"ERROR","unused":' + rejected_integer + "}\n",
        encoding="utf-8",
    )
    code, out, err = run_sqt(["triage", str(path)])
    assert code == 2 and out == "" and err.startswith("sqt:")
    assert "Traceback" not in err and rejected_integer not in err


@pytest.mark.parametrize("command", ["ticket2bug", "triage"])
def test_excessive_json_nesting_is_a_short_input_error(
    tmp_path: Path,
    command: str,
    run_sqt,
) -> None:
    nested = "[" * 3000 + "0" + "]" * 3000
    path = tmp_path / "nested.json"
    path.write_text('{"unused":' + nested + "}\n", encoding="utf-8")
    code, out, err = run_sqt([command, str(path)])
    assert code == 2 and out == "" and err.startswith("sqt:")
    assert "Traceback" not in err and nested not in err
