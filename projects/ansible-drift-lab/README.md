# Ansible read-only drift lab

Playbook, local inventory, synthetic fixture preparer and contract tests for a report-only configuration drift exercise. It does not remediate a real host.

## Original tutorials

- [Ansible Configuration Drift Checks: A Read-Only Playbook Lab](https://linuxsme.com/2026/12/30/ansible-configuration-drift-checks-read-only-playbook-lab/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

For the documented playbook environment, use a disposable approved Linux controller with Python 3.13+ and ansible-core 2.22.1. Offline contract tests use the packages pinned in `requirements-test.txt`.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```bash
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install 'ansible-core==2.22.1'
python -m pip install -r requirements-test.txt
```

## Run / integration

On the disposable lab controller, `python prepare_lab.py` creates the fixture. Review `inventory.ini`, then syntax-check with `ansible-playbook -i inventory.ini drift.yml -e @fixture.json -e "ansible_python_interpreter=$PWD/.venv/bin/python" --syntax-check`. Run the playbook only after reviewing the target and fixture.

## Test instructions and verification limits

```text
python -m unittest -v test_contract
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `drift.yml` | Release source/support file |
| `inventory.ini` | Release source/support file |
| `prepare_lab.py` | Release source/support file |
| `requirements-test.txt` | Release source/support file |
| `test_contract.py` | Unit/contract tests |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

No playbook, fixture preparer or test is executed during this backfill. Keep actual inventories, host facts and reports private. A syntax check or mocked offline test does not establish a successful live Ansible run.

## Troubleshooting / cleanup

Use the exact virtual-environment interpreter for the controller and local target. Install test-only requirements when running contract tests. Do not convert report-only tasks into remediation to hide a drift result.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

The source ZIP supplies no license file. No new license or additional reuse rights are asserted.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
