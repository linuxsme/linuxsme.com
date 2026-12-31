# Grafana uptime Terraform reference

Disabled-by-default Terraform configuration for five named public probe locations, 20-minute checks and a 15-second timeout. It is reference source, not a second deployed monitor.

## Original tutorials

- [Free Website Uptime Monitoring with Grafana Cloud: Beginner’s Guide](https://linuxsme.com/2026/12/17/free-website-uptime-monitoring-grafana-cloud/)

The full walkthrough, screenshots and explanations stay on LinuxSME. This README documents the repository package and does not reproduce the article body.

## Prerequisites

An approved Terraform installation compatible with `main.tf.json`, provider 5.3.0, an existing owner-authorized Grafana Cloud stack and reviewed account allowance. The stack supplies its Synthetic Monitoring API URL.

## Setup for an approved target

Commands assume this project folder is your working directory. Use your virtual-environment interpreter consistently; installs and application execution require your normal organizational approval. After creating `.venv`, commands shown with plain `python` require that environment to be active; alternatively substitute `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux. Creating the environment alone does not activate it.

```text
terraform init
terraform validate
```

## Run / integration

Review `main.tf.json` first. `terraform plan -var="sm_url=<your-stack-endpoint>"` may contact your account and creates sensitive local artifacts; run it only with approved authentication. `monitor_enabled` remains `false`. No `apply` is performed or recommended as an unattended action here.

## Test instructions and verification limits

```text
terraform validate
```

These are instructions, not a claim that tests ran during this backfill. Source bytes were checked against the downloaded public ZIP, Python files were parsed without execution, and documentation/paths were reviewed. No new live integration, GUI, browser, network, deployment or performance test is claimed. Historical tutorial results remain historical.

## Package map

| File | Role |
| --- | --- |
| `main.tf.json` | Release source/support file |

`SOURCE-PROVENANCE.json` records the original archive URL, archive SHA-256, included source hashes and intentionally omitted documentation/evidence. This README replaces the archive's prose documentation; source and licenses are unmodified.

## Security and side effects

Keep tokens, `.terraform`, state, plans and real variable files private. Import/review an already owned check instead of creating an unmanaged duplicate. Preserve TLS verification and `prevent_destroy`; this source does not configure or prove alert delivery.

## Troubleshooting / cleanup

All five requested probe names must resolve distinctly; do not silently substitute another region. Resolve account/quota/authentication errors before considering an enabled plan. Existing LinuxSME monitoring is not changed by this repository import.

Use a disposable lab or private sample directory. Keep generated outputs private. No automatic cleanup, overwrite or deletion of existing work is part of this import.

## License and contribution scope

No license is supplied in the original source ZIP; no license or added reuse permission is invented.

Propose focused source/test fixes rather than pasting the article into this repository. Keep educational attribution and link back to the relevant original tutorial.
