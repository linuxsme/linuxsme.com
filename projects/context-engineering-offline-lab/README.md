# Context Engineering Parts 7–13: shared offline lab

One standard-library teaching package supports retrieval, evidence dependencies, expiring memory, checkpoints, tool schemas, an extractive RAG baseline and regression evaluation. The seven articles share this folder instead of seven duplicate source copies.

## Original tutorials

- [Context Engineering Part 7: Build a Local Retrieval Baseline with SQLite FTS5](https://linuxsme.com/2026/12/10/context-engineering-local-retrieval-sqlite-fts5-part-7/)
- [Context Engineering Part 8: Filter, Rerank, and Preserve Evidence Dependencies](https://linuxsme.com/2026/12/11/context-engineering-filter-rerank-evidence-dependencies-part-8/)
- [Context Engineering Part 9: Build User-Controlled Memory with Expiry and Correction](https://linuxsme.com/2026/12/12/context-engineering-memory-expiry-correction-deletion-part-9/)
- [Context Engineering Part 10: Checkpoint Conversation History Without Inventing Facts](https://linuxsme.com/2026/12/13/context-engineering-conversation-checkpoints-recovery-part-10/)
- [Context Engineering Part 11: MCP-Ready Tool Schemas and Least-Privilege Dispatch](https://linuxsme.com/2026/12/14/context-engineering-mcp-tool-schemas-trusted-dispatch-part-11/)
- [Context Engineering Part 12: Build a RAG Pipeline with an Offline Extractive Baseline](https://linuxsme.com/2026/12/23/context-engineering-rag-pipeline-offline-extractive-baseline-part-12/)
- [Context Engineering Part 13: Evaluate Retrieval Quality and Safety Regressions](https://linuxsme.com/2026/12/24/context-engineering-retrieval-evaluation-safety-regressions-part-13/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

Python with SQLite FTS5 support; the package documents Python 3.12. No model, cloud account, shell tool or paid service is needed. The sample clock and records are synthetic.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
python -m venv .venv
python -m unittest -v test_context_lab
```

## Run / integration

Select a lesson with `python context_lab.py 7` through `python context_lab.py 13`. The optional `--output` writes a new result file and refuses an existing one. Use the relevant original article for conceptual explanations.

## Test instructions and verification limits

```text
python -m unittest -v test_context_lab
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `context_lab.py` | Release source/support file |
| `test_context_lab.py` | Unit/contract tests |
| `LICENSE` | Original license/attribution |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Keep real conversations and credentials out of synthetic fixtures. This is an offline baseline, not a live model evaluation or permission to dispatch arbitrary tools. Expiry/checkpoint examples do not establish completeness of a real conversation history.

## Troubleshooting / cleanup

If SQLite lacks FTS5, use a policy-approved Python build that includes it. If an output already exists, choose a new path rather than weakening the overwrite guard. Preserve evidence IDs when adapting fixtures.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The original MIT `LICENSE` is preserved byte-for-byte.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
