# support-qa-toolkit

[![CI](https://github.com/dkupratis-debug/support-qa-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/dkupratis-debug/support-qa-toolkit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/dkupratis-debug/support-qa-toolkit)](LICENSE)

## What it does

`sqt` turns a saved support ticket into a structured bug report and an application log into an error summary. It uses deterministic local rules and makes no network requests.

AI coding agents built this toolkit. Dave Kupratis directed the work: he scoped it, reviewed the pull requests, and verified it through tests and CI.

## Demo

![Terminal demo of sqt on the fictional Paperlane samples. sqt ticket2bug samples/tickets/export-hang.txt prints a Markdown bug report titled "Invoice CSV export spins and never downloads" for source ticket SUP-1042, severity High under the rule core_action_blocked, because a core action (export) is paired with a failure (spins). The summary describes the Billing CSV export spinner and a TypeError reading rows. The environment table lists Paperlane 2.4.1, production, macOS 14.6, and Chrome 128. The report then scrolls to the four steps, the expected CSV download, the actual spinner, and an open question asking for a request id. sqt triage samples/logs/api-morning.log then prints a log summary: 12 lines, 8 errors, 1 warning, TimeoutError seven times with one 5-minute spike of 5 errors, and ValidationError once.](docs/demo.gif)

The clip is those two commands on the fictional samples in this repository. It holds on the top of the bug report, scrolls through the rest of that report, then holds on the log summary.

## Quick start

Python 3.11 or newer, from the repository root. `python -m pip install -e .` is enough to get the `sqt` command. The `[dev]` extra adds pytest and ruff. There are no runtime dependencies beyond the Python standard library. On Debian and Ubuntu, `python3 -m venv` needs the matching venv package: `python3-venv`, or `python3.12-venv` for Python 3.12 on Ubuntu 24.04. If ensurepip is unavailable, install the package named in that error.

The bash commands below were run with Python 3.12.3. PowerShell can call the environment's Python directly, without activation or an execution-policy change.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
sqt ticket2bug samples/tickets/export-hang.txt
sqt triage samples/logs/api-morning.log
```

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m sqt ticket2bug samples/tickets/export-hang.txt
.\.venv\Scripts\python.exe -m sqt triage samples/logs/api-morning.log
```

`python -m sqt` runs either command. Add `--format json` on `triage` for the same analysis as JSON.

Use `-o report.md` to save a report. Input and output must be different files, including aliases; symbolic-link outputs are rejected. The complete UTF-8 report is written to a temporary file beside the destination, then replaces an existing regular report only after writing succeeds. Encoding or replacement failures return 2 and preserve the existing report. This replaces the file itself; it does not preserve file-specific permissions, ACLs or other metadata. [File-safety tests](tests/test_file_safety.py) cover these boundaries.

## Example output

The samples are fictional. Paperlane is a made-up invoicing app, and the tickets, request ids, and log lines were written for this project.

This is the stdout of `sqt ticket2bug samples/tickets/export-hang.txt` after `python -m pip install -e .`:

```bash
sqt ticket2bug samples/tickets/export-hang.txt
```

```text
# Bug: Invoice CSV export spins and never downloads

- **Source ticket:** SUP-1042
- **Severity:** High (`core_action_blocked`)
- **Rationale:** A core action (export) is paired with a failure (spins).

## Summary

Exporting last month's invoices from Billing never finishes. The button spinner stays up for more than two minutes, no file downloads, and the page shows no error. The browser console shows TypeError: Cannot read properties of undefined (reading 'rows').

## Environment

| Field | Value |
| --- | --- |
| Product | Paperlane |
| Version | 2.4.1 |
| Environment | production |
| OS | macOS 14.6 |
| Browser | Chrome 128 |
| Reported | 2026-03-14T09:12:00Z |
| Role | workspace admin |
| Frequency | every time |

## Steps to reproduce

1. Signed in as a workspace admin
2. Opened Billing, then Invoices
3. Set the date range to the previous calendar month
4. Clicked Export CSV

## Expected

A CSV file downloads within a few seconds.

## Actual

The spinner never stops. No file is saved. The console shows TypeError reading 'rows'.

## Open questions

- Is there a request id so this can be matched to application logs?

## Heuristics

- Parsed as text.
- Severity is the first matching rule in `sqt.severity`. Content rules outrank the priority written on the ticket.
- Steps come only from a steps field or a steps section. They are not inferred from the description.
```

`sqt triage samples/logs/api-morning.log` prints a Markdown summary of that file: 12 lines, 8 errors, 1 warning, a repeated `TimeoutError`, and one 5-minute spike. Add `--format json` for the same analysis as JSON. `python -m sqt` runs either command.

## Tests and CI

With the dev extra installed, from the repository root:

```bash
ruff check .
pytest
```

In PowerShell, use `.\.venv\Scripts\python.exe -m ruff check .` and `.\.venv\Scripts\python.exe -m pytest -q`.

The suite covers both commands, each severity rule, spike and repeat math, and bad input: an empty ticket, malformed JSON, a JSON value of the wrong type, an empty log, an unrecognized log, JSON lines that do not parse, a missing file, a directory, and a file that is not UTF-8.

GitHub Actions runs those two commands on every push and pull request. The workflow is `.github/workflows/ci.yml`: Ubuntu, Python 3.11, `ruff check .`, then `pytest -q`. The CI badge at the top links to that workflow.

## Tech stack

- Python 3.11+ (`requires-python` in `pyproject.toml`). CI uses 3.11. The bash quick start and the example output above were run with Python 3.12.3
- Standard library only at runtime (`argparse`, `json`, `re`, `datetime`, `statistics`, `pathlib`)
- pytest and ruff as the `dev` extra
- setuptools, with the `sqt` console script pointed at `sqt.cli:main`

## Limitations

- One ticket or one log goes in, and one report comes out. The tool does not open a directory of files, and it does not follow a request id from a ticket into a log.
- The package does not use the network, and it does not call a language model. Severity and the log summary are the ordered rules in `src/sqt/severity.py` and `src/sqt/logs.py`.
- The parser does not read syslog or join multi-line stack traces.
- A core action and a failure word only have to land within 160 characters, so a long ticket can pair the wrong two words.
- Steps come only from a steps field or a steps section. They are not inferred from the description.
- Timestamps without a zone are read as UTC. A type seen in only one bucket is not a spike.
- A missing path, a directory, an empty file, a file that is not UTF-8, or a file that is not a recognized shape exits 2 and prints one `sqt:` line on stderr.

## Features

- `sqt ticket2bug FILE [-o PATH]` reads a plain-text ticket or a JSON object and writes a Markdown bug report. A file whose first non-space character is `{` or `[` is JSON. Invalid JSON exits 2.
- `sqt triage FILE [--format markdown|json] [-o PATH]` reads a text log or JSON Lines and writes Markdown (the default) or JSON. It counts errors and warnings, groups errors by type, and flags spikes and repeats.
- Omit `-o` to write to stdout. Exit status is 0 when a report is written and flushed. It is 2 for an invalid input or a failed output write, including a closed pipe; those cases print one short `sqt:` line on stderr. File output with `-o` does not require an open stdout pipe.
- Severity is the first matching rule in `src/sqt/severity.py`. The report names the rule and gives a one-line rationale. Content rules outrank the priority written on the ticket.
- Steps come only from a steps field or a steps section. A description paragraph stays a description. Missing product, version, environment, steps, expected result, actual result, frequency, role, time, or a request id becomes an open question. Free text can already answer frequency, role, time, or request id, so a labeled field is not the only way those questions clear.
- Text labels and JSON field aliases live in `src/sqt/tickets.py`.
- The package does not use the network. Runtime dependencies are the Python standard library.

### Severity

`sqt ticket2bug --help` points here. First match wins.

| Order | Rule | Level | What matches |
| --- | --- | --- | --- |
| 1 | `data_loss` | critical | "data loss", or records, files, invoices, documents, or data described as deleted, wiped, erased, corrupted, disappeared, or gone |
| 2 | `security` | critical | XSS, CSRF, SQL injection, account takeover, privilege escalation, unauthorized access, a security breach, or a credential leak. A password, token, or API key described as exposed, leaked, or logged also matches. The word "security" alone does not |
| 3 | `total_outage` | critical | The site, app, service, or production is down, the text says "complete outage", or all users or customers cannot or are unable |
| 4 | `http_500_or_crash` | high | A crash, a traceback, an uncaught exception, an internal server error, or an HTTP 500 |
| 5 | `core_action_blocked` | high | A core action (sign in, pay, checkout, export, download, upload, save, delete) and a failure word within 160 characters |
| 6 | `cosmetic` | low | Typo, spelling, wording, alignment, "pixel", or the wrong color (or colour). This stays low even when the ticket says urgent |
| 7 | `stated_urgent` | high | Priority is urgent, critical, highest, blocker, high, P0, Sev-0, Sev0, Sev-1, or Sev1, and nothing above matched. A stated "critical" is reported as high |
| 8 | `stated_low` | low | Priority is low, minor, trivial, lowest, P3, P4, Sev-3, or Sev3, and nothing above matched |
| 9 | `intermittent` | medium | The text says intermittent, sometimes, occasionally, or workaround, and nothing above matched |
| 10 | `default` | medium | Nothing above matched, so the report stays in the queue |

### Logs

`src/sqt/logs.py` accepts these line shapes:

```text
2026-03-14T09:02:14Z ERROR api error_type=TimeoutError message="billing upstream timed out"
2026-03-14 09:05:12,018 ERROR paperlane.billing: TimeoutError: upstream timed out
[2026-03-14T09:02:14Z] [ERROR] message
{"ts": "2026-03-14T11:00:05Z", "level": "ERROR", "error_type": "JobFailed", "message": "export job 441 failed"}
```

Records are separated by LF, CRLF, or CR line endings. Unicode separators inside JSON strings remain part of the record, so they do not drop errors or shift reported line numbers.

The level is the token after the timestamp, or the JSON `level`, `severity`, or `lvl`. `ERROR`, `FATAL`, and `CRITICAL` are errors. `WARN` and `WARNING` are warnings. Other levels are counted as parsed context. Blank lines are ignored. A line that does not match, including JSON beyond the parser's number or nesting limits, is skipped and listed. If the file is non-empty and nothing matches, the command exits 2.

Error type, first match wins: an `error_type` or `exception` field, then an exception class such as `TimeoutError`, then an HTTP 5xx status (`HTTP_502`), then the message with numbers and UUIDs replaced by `#`.

Timestamps without a zone are read as UTC. Spike buckets are 5 minutes, per error type. A spike needs at least 3 events in the bucket and a count at least 3× the median of that type's non-empty buckets. A type seen in only one bucket is not a spike. The same type on at least 3 lines anywhere in the file is a repeated issue.

An invalid timestamp or an offset that falls outside Python's UTC date range keeps the event in the error counts, with an untimed-event note; it is excluded from time windows and spike buckets. [Parser-boundary tests](tests/test_parse_boundaries.py) cover range recovery and rejected JSON numbers.

The parser does not read syslog or join multi-line stack traces. A core action and a failure word only have to land within 160 characters, so a long ticket can pair the wrong two words. One ticket or one log goes in, and one report comes out.

## Project layout

```text
.github/workflows/ci.yml          GitHub Actions workflow named CI
LICENSE                           MIT
pyproject.toml                    package metadata and the sqt script
README.md
docs/demo.gif                     terminal demo of the sample ticket and log
samples/logs/api-morning.log      text log, TimeoutError spike
samples/logs/worker.jsonl         JSON Lines, repeated JobFailed, no spike
samples/tickets/export-hang.txt   text ticket used in the example above
samples/tickets/login-loop.json   JSON ticket, High under http_500_or_crash
samples/tickets/sparse.txt        cosmetic complaint, Low, mostly open questions
src/sqt/__init__.py               package version
src/sqt/__main__.py               python -m sqt
src/sqt/cli.py                    commands, output files, exit codes
src/sqt/errors.py                 sqt: errors
src/sqt/logs.py                   log parsing, spikes, repeats
src/sqt/render.py                 Markdown and JSON
src/sqt/severity.py               ordered severity rules
src/sqt/tickets.py                text and JSON ticket parsing
tests/                            pytest modules for the CLI, severity, both commands, and sample data
```

`samples/tickets/login-loop.json` came out High under `http_500_or_crash` because the actual result says `status 500`. `samples/tickets/sparse.txt` came out Low under `cosmetic`. `samples/logs/worker.jsonl` with `--format json` lists `JobFailed` as repeated and leaves `spikes` empty.

## License

MIT. Copyright (c) 2026 David Kupratis. See [LICENSE](LICENSE).
