# Small Python solution labs

A shared set of small teaching helpers covers repeated cron commands, redaction demonstrations, disk-growth reporting and citation-ID validation. Additional bundled support modules stay with their shared test suite; no unpublished lesson is presented as a published article.

## Original tutorials

- [Python Cron Inventory: Find Repeated Job Commands](https://linuxsme.com/2026/12/13/python-cron-inventory-repeated-job-commands/)
- [Redact Secrets Before Sending Logs to an LLM](https://linuxsme.com/2026/12/13/redact-secrets-linux-logs-before-llm/)
- [Python Disk Growth Report: Avoid False Forecasts](https://linuxsme.com/2026/12/27/python-disk-growth-report-observation-limits/)
- [Validate LLM Citation IDs Before Displaying Answers](https://linuxsme.com/2026/12/27/validate-llm-citation-ids-answer-boundary/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Python 3 with the standard library. Inspect each module's function signatures and its synthetic unit tests before supplying real input.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
python -m venv .venv
python -m unittest -v test_sunday_labs
```

## Run / integration

Start from `test_sunday_labs.py` to see the supported inputs and expected results. Import the selected helper into your own reviewed program; these modules are not advertised as a complete deployment or a universal CLI.

## Test instructions and verification limits

```text
python -m unittest -v test_sunday_labs
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `cron_inventory.py` | Release source/support file |
| `redact_demo.py` | Release source/support file |
| `growth_report.py` | Release source/support file |
| `citation_gate.py` | Release source/support file |
| `cidr_audit.py` | Release source/support file |
| `conflict_register.py` | Release source/support file |
| `cache_lab.py` | Release source/support file |
| `health_probe.py` | Release source/support file |
| `outcome_event.py` | Release source/support file |
| `shutdown_lab.py` | Release source/support file |
| `test_sunday_labs.py` | Unit/contract tests |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Regex-based redaction is only a demonstration, not a guarantee that every secret is removed. Growth estimates and citation gates do not establish operational correctness or factual accuracy. Use fabricated input until your data handling is approved.

## Troubleshooting / cleanup

Keep all bundled modules alongside the shared test file so imports resolve. Consult the linked article for the particular lab's assumptions; do not interpret a passing synthetic test as a production audit.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The source ZIP supplies no license file. This import does not invent a license or grant additional reuse rights; ask the maintainer before redistribution beyond applicable rights.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
