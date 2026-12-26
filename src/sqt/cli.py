"""Command line for ticket2bug and triage.

Exit status is 0 on a written report and 2 on a bad invocation or a bad file.
Known input problems are printed as ``sqt: ...`` on stderr. They do not
produce a traceback.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from sqt.errors import SqtError
from sqt.logs import triage_file
from sqt.render import render_bug_report, render_triage_json, render_triage_markdown
from sqt.tickets import load_ticket

_BUG_EPILOG = """\
severity rules run in order: data loss, security, total outage, HTTP 500 or
crash, blocked core action, cosmetic wording, stated urgent priority, stated
low priority, intermittent, then a medium default. The report names the rule
that fired. See the README for the full list.
"""

_TRIAGE_EPILOG = """\
a spike is a 5-minute bucket of one error type with at least 3 events and a
count at least 3x that type's median non-empty bucket. The same type on at
least 3 lines, anywhere in the file, is a repeated issue.
"""


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns a process exit code."""

    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "ticket2bug":
            text = render_bug_report(load_ticket(Path(args.file)))
        else:
            report = triage_file(Path(args.file))
            if args.format == "json":
                text = render_triage_json(report)
            else:
                text = render_triage_markdown(report)
        _emit(text, args.output, source=Path(args.file))
    except SqtError as exc:
        print(f"sqt: {exc}", file=sys.stderr)
        return exc.exit_code
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sqt",
        description="Turn support tickets and app logs into bug reports and triage summaries.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ticket = subparsers.add_parser(
        "ticket2bug",
        help="Write a Markdown bug report from a plain-text or JSON ticket",
        description="Read a support ticket and write a structured Markdown bug report.",
        epilog=_BUG_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ticket.add_argument("file", help="Path to a plain-text or JSON ticket")
    ticket.add_argument(
        "-o",
        "--output",
        help="Write the report to this path instead of stdout",
    )

    triage = subparsers.add_parser(
        "triage",
        help="Summarize error counts, spikes, and repeats in an application log",
        description="Scan an application log and summarize errors by type.",
        epilog=_TRIAGE_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    triage.add_argument("file", help="Path to a text log or JSON-lines log")
    triage.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )
    triage.add_argument(
        "-o",
        "--output",
        help="Write the summary to this path instead of stdout",
    )
    return parser


def _discard_failed_stdout() -> None:
    """Avoid retrying a failed process stdout buffer during interpreter shutdown."""
    if sys.stdout is not sys.__stdout__:
        # Embedded callers own their replacement streams and their descriptors.
        return
    try:
        descriptor = sys.stdout.fileno()
    except (AttributeError, OSError, ValueError):
        return
    try:
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), descriptor)
    except OSError:
        # Keep the original short output error when cleanup is unavailable.
        pass


def _emit(text: str, output: str | None, *, source: Path) -> None:
    if not text.endswith("\n"):
        text += "\n"
    try:
        payload = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise SqtError("report cannot be encoded as UTF-8; check the input text") from exc
    if output is None:
        try:
            sys.stdout.write(text)
            sys.stdout.flush()
        except UnicodeEncodeError as exc:
            raise SqtError(
                "terminal encoding cannot display this report; use -o for a UTF-8 file"
            ) from exc
        except OSError as exc:
            _discard_failed_stdout()
            raise SqtError("could not write report to standard output") from exc
        return
    path = Path(output)
    temporary = None
    try:
        if path.resolve() == source.resolve() or (path.exists() and path.samefile(source)):
            raise SqtError("input and output must be different files")
        if path.is_symlink():
            raise SqtError("output must be a regular path, not a symbolic link")
        # A sibling temporary file keeps replacement on the same filesystem.
        # Encoding and writing must finish before the existing report is touched.
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix=".sqt-", suffix=".tmp", dir=path.parent, delete=False
        ) as target:
            temporary = Path(target.name)
            target.write(payload)
        os.replace(temporary, path)
    except OSError as exc:
        reason = exc.strerror or "unable to write"
        raise SqtError(f"could not write {path}: {reason}") from exc
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as exc:
                raise SqtError(f"could not remove temporary report {temporary}") from exc


if __name__ == "__main__":
    raise SystemExit(main())
