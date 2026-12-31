# YouTube queue publisher reference source

Original article source for reviewed-job enqueueing, OAuth and a bounded queue publisher. This is a reference release, not a replacement for the existing HOME publisher.

## Original tutorials

- [Auto-Upload Generated Videos to YouTube with Python: OAuth, SEO and Safe Scheduling](https://linuxsme.com/2026/12/30/auto-upload-generated-videos-youtube-python-oauth/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Approved Windows Python 3.12, pinned dependencies, and separately owner-authorized Google OAuth/channel access for live operations. Offline tests use synthetic/mocked jobs.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run / integration

Read the original article and `youtube_publisher.py --help` first. `example.manifest.json` is a blocked reference example, not an accepted upload. Do not enqueue it, authorize another publisher or run `worker --publish` against the existing LinuxSME queue.

## Test instructions and verification limits

```text
.\.venv\Scripts\python.exe -m unittest discover -v
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `enqueue_job.py` | Release source/support file |
| `example.manifest.json` | Release source/support file |
| `install-task.ps1` | Release source/support file |
| `LICENSE` | Original license/attribution |
| `requirements.txt` | Release source/support file |
| `test_enqueue.py` | Unit/contract tests |
| `test_publisher.py` | Unit/contract tests |
| `youtube_publisher.py` | Release source/support file |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

No installer, OAuth flow, queue operation or upload runs here. Never commit client secrets, token files, SQLite state, accepted MP4s or real manifests. Existing UNKNOWN upload outcomes must not be reset or reuploaded from this source package.

## Troubleshooting / cleanup

Separate accepted producer evidence from a local manifest assertion. Verify channel identity and inspect the exact existing queue before any independently authorized live operation. A failed or uncertain upload is not authorization to enqueue a duplicate.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The original MIT `LICENSE` is retained byte-for-byte.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
