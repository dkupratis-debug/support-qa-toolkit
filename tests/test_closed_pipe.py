"""Exercise output failure through the interpreter's final buffered flush."""

import json
import os
import subprocess
import sys

import pytest

from paths import ROOT
from sqt.cli import main


def run_closed_pipe(arguments, *, unbuffered=False):
    read_descriptor, write_descriptor = os.pipe()
    os.close(read_descriptor)
    environment = os.environ.copy()
    environment.pop("PYTHONUNBUFFERED", None)
    environment["PYTHONPATH"] = str(ROOT / "src")
    try:
        return subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                *(["-u"] if unbuffered else []),
                "-m",
                "sqt",
                *arguments,
            ],
            stdout=write_descriptor,
            stderr=subprocess.PIPE,
            env=environment,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
    finally:
        os.close(write_descriptor)


@pytest.mark.parametrize("unbuffered", [False, True])
@pytest.mark.parametrize("kind", ["small-ticket", "small-triage", "large-ticket"])
def test_closed_pipe_has_one_output_error_and_exit_two(tmp_path, kind, unbuffered):
    if kind == "small-triage":
        arguments = ["triage", str(ROOT / "samples/logs/api-morning.log"), "--format", "json"]
    elif kind == "small-ticket":
        arguments = ["ticket2bug", str(ROOT / "samples/tickets/export-hang.txt")]
    else:
        ticket = tmp_path / "fictional.json"
        ticket.write_text(
            json.dumps(
                {
                    "subject": "Fictional output test",
                    "description": "Fictional detail. " * 8000,
                }
            ),
            encoding="utf-8",
        )
        arguments = ["ticket2bug", str(ticket)]
    result = run_closed_pipe(arguments, unbuffered=unbuffered)
    assert result.returncode == 2
    assert result.stderr == "sqt: could not write report to standard output\n"


def test_file_output_still_succeeds_when_stdout_is_closed(tmp_path):
    destination = tmp_path / "report.md"
    result = run_closed_pipe(
        [
            "ticket2bug",
            str(ROOT / "samples/tickets/export-hang.txt"),
            "-o",
            str(destination),
        ]
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert "##" in destination.read_text(encoding="utf-8")


@pytest.mark.parametrize("operation", ["write", "flush"])
def test_embedded_output_error_keeps_callers_file_descriptor(
    tmp_path, monkeypatch, capsys, operation
):
    destination = tmp_path / "host.txt"
    with destination.open("wb", buffering=0) as host:

        class EmbeddedStdout:
            def fileno(self):
                return host.fileno()

            def write(self, text):
                if operation == "write":
                    raise OSError("fictional write failure")
                return len(text)

            def flush(self):
                raise OSError("fictional flush failure")

        host.write(b"before\n")
        with monkeypatch.context() as patch:
            patch.setattr(sys, "stdout", EmbeddedStdout())
            assert main(["ticket2bug", str(ROOT / "samples/tickets/export-hang.txt")]) == 2
        host.write(b"after\n")
    assert destination.read_bytes() == b"before\nafter\n"
    assert capsys.readouterr().err == "sqt: could not write report to standard output\n"
