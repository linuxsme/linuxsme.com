# PuTTY local log analyzer source

Windows GUI and local analysis helpers for PuTTY session logging, with an optional local AI path. The public sample is explicitly synthetic. Full article copies in the original `docs/GUIDE.md` and `docs/GUIDE.html` are intentionally not republished.

## Original tutorials

- [PuTTY Logging on Windows 11: Analyze Linux Sessions with Local AI](https://linuxsme.com/2026/12/10/putty-session-logging-windows-11-local-ai-log-analysis/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Approved Python with Tk, standard PuTTY, and optionally an approved local Ollama installation. Review logging changes and organizational policy before opening the GUI.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m unittest -v test_offline
```

## Run / integration

Review `app.py --inspect` for a read-only view of logging settings. A normal GUI launch can manage PuTTY logging fields, so use it only after approving those changes on your own machine. Test with `synthetic-example.log`, never real organizational logs.

## Test instructions and verification limits

```text
.\.venv\Scripts\python.exe -m unittest -v test_offline
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `app.py` | Release source/support file |
| `log_core.py` | Release source/support file |
| `putty_logging.py` | Release source/support file |
| `network_policy.py` | Release source/support file |
| `test_offline.py` | Unit/contract tests |
| `LICENSE` | Original license/attribution |
| `synthetic-example.log` | Synthetic test input |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Logging may capture credentials and confidential session data. Never commit real logs, registry exports, prompts, model responses or backup settings. `--restore` changes managed logging fields; it is not an automatic action of this import.

## Troubleshooting / cleanup

Keep source modules together. Separate synthetic offline-test success from live GUI, PuTTY capture, model inference and performance verification. Network-policy or trust failures require approved configuration, not a bypass.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The original MIT `LICENSE` is retained byte-for-byte.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
