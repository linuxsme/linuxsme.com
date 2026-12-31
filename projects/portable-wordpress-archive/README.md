# Portable WordPress archive source

Source for a content-preserving offline reader, asset capture, integrity checking and private health reporting. This is not an uploaded mirror of LinuxSME articles or a publicly hosted site archive.

## Original tutorials

- [Archive WordPress as a Portable Offline Website with Python](https://linuxsme.com/2026/12/17/archive-wordpress-portable-offline-website-python/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Approved Windows Python 3.12, Google Chrome for the browser checks, pinned dependencies, and permission to capture your chosen public site. Provide a private writable output directory.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run / integration

Review `init_config.py --help` before creating your own config and private output location. `archive_builder.py --config <private-config-path>` performs network requests and writes a site archive; it is not run here. `videos.json` is the original empty owner-video list.

## Test instructions and verification limits

```text
.\.venv\Scripts\python.exe run_tests.py
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `archive_common.py` | Release source/support file |
| `archive_assets.py` | Release source/support file |
| `archive_html.py` | Release source/support file |
| `archive_verify.py` | Release source/support file |
| `archive_builder.py` | Release source/support file |
| `archive_monitor.py` | Release source/support file |
| `archive_videos.py` | Release source/support file |
| `run_task.py` | Release source/support file |
| `verify_browser.py` | Release source/support file |
| `init_config.py` | Release source/support file |
| `verify_restore.py` | Release source/support file |
| `site.css` | Release source/support file |
| `search.js` | Release source/support file |
| `ARCHIVE-README.txt` | Release source/support file |
| `requirements.txt` | Release source/support file |
| `videos.json` | Release source/support file |
| `install-weekly-task.ps1` | Release source/support file |
| `test_archive.py` | Unit/contract tests |
| `test_improvements.py` | Unit/contract tests |
| `test_public_release.py` | Unit/contract tests |
| `run_tests.py` | Release source/support file |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Keep downloaded article mirrors, videos, actual config, storage reports and task state out of GitHub. No archive capture, browser launch, task registration, retention deletion or existing archive modification occurs during this import.

## Troubleshooting / cleanup

Separate saved acceptance evidence from incomplete builds. Use the same Python environment for tests/builds and a valid approved Chrome path for browser checks. Do not call a partial archive accepted, remove integrity guards or publish copied site content.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The source ZIP contains no license file. This import supplies no invented license or additional redistribution grant.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
