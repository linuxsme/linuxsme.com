# WPStats Local: private WordPress traffic reports

Windows command-line reporting source with an OAuth login helper and Windows credential adapter. It produces private traffic reports rather than publishing analytics.

## Original tutorials

- [Daily WordPress Traffic Reports with Python and Windows Task Scheduler](https://linuxsme.com/2026/12/09/daily-wordpress-traffic-reports-python-windows-task-scheduler/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

An approved Windows Python installation; the original tutorial used Python 3.12. Owner access to your own WordPress.com application/site is needed for live reporting. The synthetic checks need no live login.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe traffic_report.py --self-test
.\.venv\Scripts\python.exe login_wordpress.py --self-test
```

## Run / integration

Use `traffic_report.py --demo` for synthetic output first. For owner-authorized live use, copy `config.example.json` to a private `config.json`, replace both example IDs, and review `login_wordpress.py` before interactive login. Then run `traffic_report.py` under the same Windows user.

## Test instructions and verification limits

```text
.\.venv\Scripts\python.exe traffic_report.py --self-test
.\.venv\Scripts\python.exe login_wordpress.py --self-test
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `traffic_report.py` | Release source/support file |
| `login_wordpress.py` | Release source/support file |
| `windows_credentials.py` | Release source/support file |
| `install_schedule.py` | Release source/support file |
| `settings.py` | Release source/support file |
| `config.example.json` | Release source/support file |
| `LICENSE` | Original license/attribution |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Never put client secrets or tokens in config or source control. OAuth credentials, raw statistics, reports and task state stay private. `install_schedule.py` is optional source only: this import installs no task and changes no existing schedule.

## Troubleshooting / cleanup

A missing credential, invalid token or incorrect site/client ID is not permission to bypass authentication. Use an approved interactive Windows session and review the original article's recovery procedure. Do not run task installation until an owner-authorized report succeeds.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The original MIT `LICENSE` is preserved byte-for-byte.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
