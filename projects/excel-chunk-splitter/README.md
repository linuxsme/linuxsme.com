# Excel Chunk Splitter 1.2.2

Python package and CLI/GUI for splitting large XLSX inputs and checking output integrity. The package includes source and synthetic tests, not workbooks or reports containing user data.

## Original tutorials

- [Excel File Too Big to Upload to ChatGPT? Split It with Python](https://linuxsme.com/2026/12/22/split-large-excel-file-chatgpt-python/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Python 3.10+ and the pinned openpyxl requirement; Tk is needed for the GUI. Read the original article for actual historical test environments and limitations; no new platform matrix is claimed here.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
python -m venv .venv
python -m pip install -r requirements.txt
```

## Run / integration

Review `python -m xlsxsplit --help`. On a private sample copy, `python -m xlsxsplit sample.xlsx` produces chunks; `python -m xlsxsplit verify sample.xlsx sample_split` checks them. `--gui` opens the optional GUI. None of these applications is executed by this import.

## Test instructions and verification limits

```text
python -m unittest -v test_xlsxsplit
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `LICENSE` | Original license/attribution |
| `requirements.txt` | Release source/support file |
| `test_xlsxsplit.py` | Unit/contract tests |
| `xlsxsplit/__init__.py` | Release source/support file |
| `xlsxsplit/__main__.py` | Release source/support file |
| `xlsxsplit/cli.py` | Release source/support file |
| `xlsxsplit/core.py` | Release source/support file |
| `xlsxsplit/gui.py` | Release source/support file |
| `xlsxsplit/prompt.py` | Release source/support file |
| `xlsxsplit/verify.py` | Release source/support file |
| `xlsxsplit/writer.py` | Release source/support file |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Keep original and generated workbooks/private prompts outside Git. Values-only and best-effort formatting modes have different preservation limits; do not claim formulas, styles or unsupported workbook features are universally preserved. Review any overwrite option before using it.

## Troubleshooting / cleanup

Use the same environment for CLI, GUI and verification. Work from a private copy and inspect verification results before uploading chunks anywhere. A size limit is not proof that sensitive information is safe to disclose.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The original MIT `LICENSE` is preserved byte-for-byte.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
