# blog2video public release candidate

The article's original public release-candidate source parses technical HTML, renders slides and assembles narrated video. It is not a copy of LinuxSME's current private/deployed renderer or queue.

## Original tutorials

- [blog2video: Convert Technical Blog Posts into 1080p Tutorials with Python](https://linuxsme.com/2026/12/14/blog2video-python-blog-to-video-tutorial/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Python 3.10+, the pinned core dependencies, approved scalable fonts, and FFmpeg/FFprobe with the required encoders for video assembly. Live speech and YouTube need separate network/account authorization.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
python -m venv .venv
python -m pip install -r requirements.txt
```

## Run / integration

A reviewed render-only sample is `python main.py --html example.html --output preview --render-only`. Even preview rendering is application execution; run it only on your approved target. Read the original article before selecting live narration, FFmpeg or OAuth options.

## Test instructions and verification limits

```text
python -m unittest -v test_release
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `main.py` | Release source/support file |
| `parser.py` | Release source/support file |
| `renderer.py` | Release source/support file |
| `builder.py` | Release source/support file |
| `requirements.txt` | Release source/support file |
| `requirements-youtube.txt` | Release source/support file |
| `LICENSE` | Original license/attribution |
| `example.html` | Release source/support file |
| `smoke_test.py` | Release source/support file |
| `test_release.py` | Unit/contract tests |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

This import generates and uploads no video, installs no publisher, and changes no existing job. `smoke_test.py` uses real FFmpeg; it is not a lightweight unit-test substitute. Keep OAuth material and private articles out of the repository.

## Troubleshooting / cleanup

Check exact FFmpeg encoders, font availability and the chosen HTML selector without weakening text-preservation checks. The RC is not advertised as the later production renderer or as newly tested on Linux/YouTube.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

Original MIT `LICENSE` retained. FFmpeg, fonts and dependencies keep their own terms.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
