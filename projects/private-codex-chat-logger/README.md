# Private Codex original-text logger

Community Python source for a private daily archive of selected visible Codex messages and tool records. The repository contains only implementation and synthetic tests, not chat history or a private archive.

## Original tutorials

- [Automatically Save Original VS Code Codex Chats on Windows: A Private Daily Logger](https://linuxsme.com/2026/12/16/save-original-vscode-codex-chats-windows-daily-logger/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Approved Windows Python 3.12 with the standard library and permission to read the explicitly configured local session directory. This is not an official session export API.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m unittest -v test_logger
```

## Run / integration

Review `logger.py --help` and the original article, then create your own private config outside tracked source. Supply that config with `--config`. `verify_archive.py` is an opt-in integrity check against your own archive, not a public export.

## Test instructions and verification limits

```text
.\.venv\Scripts\python.exe -m unittest -v test_logger
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `logger.py` | Release source/support file |
| `test_logger.py` | Unit/contract tests |
| `verify_archive.py` | Release source/support file |
| `install-task.ps1` | Release source/support file |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Never publish actual configs, messages, databases, tool payloads, task exports or verification reports. Logs may contain secrets entered by a user. The importer does not run the logger or `install-task.ps1`, inspect private sessions or create a schedule.

## Troubleshooting / cleanup

Future session formats may require source updates. Integrity hashes are neither encryption nor proof that every session/attachment was exported. Pause your own logger before copying its SQLite state; do not delete or reset an existing archive.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

No license file is supplied in the source ZIP. No new license or additional reuse permission is asserted here.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
