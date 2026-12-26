"""A failed report must leave source and existing output bytes intact."""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

import pytest

from sqt.cli import main


@pytest.fixture
def ticket(tmp_path: Path) -> Path:
    path = tmp_path / "ticket.json"
    path.write_text('{"subject":"Fictional export failed"}', encoding="utf-8")
    return path


@pytest.mark.parametrize("alias", ["exact", "parent-segment", "hardlink"])
def test_input_cannot_be_used_as_output(ticket: Path, alias: str, run_sqt) -> None:
    original = ticket.read_bytes()
    output = ticket
    if alias == "parent-segment":
        folder = ticket.parent / "subfolder"
        folder.mkdir()
        output = folder / ".." / ticket.name
    elif alias == "hardlink":
        output = ticket.with_name("alias.json")
        os.link(ticket, output)
    code, out, err = run_sqt(["ticket2bug", str(ticket), "-o", str(output)])
    assert code == 2 and out == ""
    assert "input" in err.lower() and "output" in err.lower()
    assert ticket.read_bytes() == original
    assert output.read_bytes() == original


def test_log_source_is_also_protected(tmp_path: Path, run_sqt) -> None:
    source = tmp_path / "app.log"
    source.write_text('2026-12-26T09:00:00Z ERROR message="Fictional failure"\n', encoding="utf-8")
    original = source.read_bytes()
    code, out, err = run_sqt(["triage", str(source), "-o", str(source)])
    assert code == 2 and out == "" and err.startswith("sqt:")
    assert source.read_bytes() == original


def test_output_symlink_is_not_followed_or_replaced(ticket: Path, tmp_path: Path, run_sqt) -> None:
    original = tmp_path / "original.md"
    original.write_bytes(b"existing report\n")
    link = tmp_path / "link.md"
    try:
        link.symlink_to(original)
    except OSError:
        pytest.skip("symbolic links are unavailable for this user")
    code, out, err = run_sqt(["ticket2bug", str(ticket), "-o", str(link)])
    assert code == 2 and out == "" and "symbolic" in err.lower()
    assert link.is_symlink()
    assert original.read_bytes() == b"existing report\n"


@pytest.mark.parametrize("existing", [True, False])
def test_unencodable_report_never_truncates_or_creates_output(
    ticket: Path,
    tmp_path: Path,
    existing: bool,
    run_sqt,
) -> None:
    ticket.write_text(json.dumps({"subject": "fictional \ud800 text"}), encoding="utf-8")
    output = tmp_path / "report.md"
    if existing:
        output.write_bytes(b"previous useful report\n")
    before = set(tmp_path.iterdir())
    code, out, err = run_sqt(["ticket2bug", str(ticket), "-o", str(output)])
    assert code == 2 and out == ""
    assert "UTF-8" in err and "Traceback" not in err
    assert set(tmp_path.iterdir()) == before
    if existing:
        assert output.read_bytes() == b"previous useful report\n"


def test_unencodable_stdout_has_the_same_short_error(ticket: Path, run_sqt) -> None:
    ticket.write_text(json.dumps({"subject": "fictional \ud800 text"}), encoding="utf-8")
    code, out, err = run_sqt(["ticket2bug", str(ticket)])
    assert code == 2 and out == ""
    assert "UTF-8" in err and "Traceback" not in err


def test_terminal_encoding_failure_returns_error_and_offers_file_output(
    ticket: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ticket.write_text(json.dumps({"subject": "Fictional caf\u00e9 failure"}), encoding="utf-8")
    stream = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", stream)
        code = main(["ticket2bug", str(ticket)])
    assert code == 2
    assert "-o" in capsys.readouterr().err


def test_replace_failure_preserves_report_and_cleans_temporary_file(
    ticket: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_sqt,
) -> None:
    output = tmp_path / "report.md"
    output.write_bytes(b"existing report\n")
    before = set(tmp_path.iterdir())

    def denied(*args, **kwargs):
        raise PermissionError("replacement denied")

    monkeypatch.setattr(os, "replace", denied)
    code, out, err = run_sqt(["ticket2bug", str(ticket), "-o", str(output)])
    assert code == 2 and out == "" and err.startswith("sqt:")
    assert output.read_bytes() == b"existing report\n"
    assert set(tmp_path.iterdir()) == before


def test_success_replaces_output_once_without_changing_input(
    ticket: Path, tmp_path: Path, run_sqt
) -> None:
    original = ticket.read_bytes()
    output = tmp_path / "report.md"
    output.write_bytes(b"old report")
    code, out, err = run_sqt(["ticket2bug", str(ticket), "-o", str(output)])
    assert code == 0 and out == "" and err == ""
    assert output.read_text(encoding="utf-8").startswith("# Bug: Fictional export failed\n")
    assert ticket.read_bytes() == original
    assert set(tmp_path.iterdir()) == {ticket, output}
