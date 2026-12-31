# LinuxSME source projects and solution catalog

This folder complements the repository's existing [published-post index](../README.md). The full tutorials remain on [LinuxSME](https://linuxsme.com/); this catalog provides reviewed source packages, developer-facing READMEs and direct links to other solutions.

## Coverage of the December 31, 2026 scan

- All **124 published posts** were scanned; drafts/future posts were not imported.
- **13 source-only packages** cover **22 articles**, including shared lab bundles rather than duplicate source copies.
- The [Windows Break Reminder](windows-11-break-reminder/) links its existing owner-published repository; no migration is performed.
- **91 additional coding/operational/conceptual guides** link directly to their original articles. A snippet is not invented into a complete, newly tested project.
- Ten introductions, resource/career/editorial pieces, a personal essay and the moved-guide placeholder are outside this source/solution catalog; they remain in the untouched root index.

## Available source packages

| Package and detailed README | Article IDs | Original source/support files |
| --- | --- | --- |
| [WPStats Local: private WordPress traffic reports](wpstats-local/) | 578 | 7 |
| [Context Engineering Parts 7–13: shared offline lab](context-engineering-offline-lab/) | 586, 587, 588, 589, 590, 591, 592 | 3 |
| [Small Python solution labs](sunday-python-labs/) | 669, 670, 674, 675 | 11 |
| [RPM CVE Triage 1.0.0](rpm-cve-triage-v1/) | 687 | 14 |
| [RPM CVE Triage 2.1.0 source](rpm-cve-triage-v2/) | 690 | 25 |
| [PuTTY local log analyzer source](putty-local-log-analyzer/) | 727 | 7 |
| [blog2video public release candidate](blog2video-public-rc1/) | 813 | 10 |
| [Private Codex original-text logger](private-codex-chat-logger/) | 859 | 4 |
| [Portable WordPress archive source](portable-wordpress-archive/) | 865 | 21 |
| [Grafana uptime Terraform reference](grafana-uptime-example/) | 871 | 1 |
| [Excel Chunk Splitter 1.2.2](excel-chunk-splitter/) | 898 | 11 |
| [Ansible read-only drift lab](ansible-drift-lab/) | 922 | 5 |
| [YouTube queue publisher reference source](youtube-publisher-reference/) | 939 | 8 |

Each package README covers prerequisites, setup, entry points, test commands, side effects, troubleshooting and license status. `SOURCE-PROVENANCE.json` records the original public ZIP URL, SHA-256, imported file hashes and omitted files.

## How to use this repository

1. Read the relevant original article and project README.
2. Review the source and license, then use an approved isolated environment.
3. Install only the package's reviewed dependencies and run its documented tests yourself.
4. Keep credentials, real data and generated outputs private; do not run installers or deployment commands against an existing setup without review.

Backfill validation is static: archive/source integrity, Python parsing, safe paths and documentation links. **No imported application, runtime test, scheduled task, deployment, browser, OAuth flow, archive capture, rendering job or YouTube upload was executed.** Source releases and their historical testing limitations are retained; this catalog is not a current production certification.

## Other coding and solution posts

These links are intentional. Where no reviewed complete source bundle was available, the article remains the source of instructions rather than publishing guessed code, article copies or fragments labeled as runnable releases.

### Linux & System Administration

| Original solution/tutorial | Coverage here |
| --- | --- |
| [Register RHEL with the No-Cost Red Hat Developer Subscription](https://linuxsme.com/2025/12/22/free-redhat-support-subscriptions-a-step-by-step-guide/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux Disk Space Troubleshooting: A Safe Diagnostic Workflow](https://linuxsme.com/2026/12/03/linux-disk-space-troubleshooting-safe-workflow/) | Article link; code snippets are not repackaged as a tested application. |
| [Diagnose a Failed systemd Service Without Guesswork](https://linuxsme.com/2026/12/03/diagnose-failed-systemd-service-linux/) | Article link; code snippets are not repackaged as a tested application. |
| [Use KeePassXC as a TOTP Authenticator: Setup and Security](https://linuxsme.com/2026/12/04/keepassxc-totp-authenticator-setup-security/) | Article link; conceptual/workflow guide, no runnable source bundle. |
| [Build an AI Agent to Analyze Linux System Logs](https://linuxsme.com/2026/12/04/ai-agent-analyze-linux-var-log-messages/) | Article link; code snippets are not repackaged as a tested application. |
| [Run a Python Web App as a Rootless Podman Service with Quadlet](https://linuxsme.com/2026/12/04/rootless-podman-quadlet-python-health-service/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux DNS Troubleshooting: Diagnose Name Resolution Step by Step](https://linuxsme.com/2026/12/04/linux-dns-troubleshooting-resolvectl-getent-dig/) | Article link; code snippets are not repackaged as a tested application. |
| [ChatGPT Scheduled Tasks vs Linux Cron: A System Administrator’s Guide](https://linuxsme.com/2026/12/04/chatgpt-scheduled-tasks-vs-linux-cron-system-admin-guide/) | Article link; code snippets are not repackaged as a tested application. |
| [Tokenization and Embeddings for Linux Admins: Search Logs by Meaning](https://linuxsme.com/2026/12/05/tokenization-embeddings-linux-admins-semantic-log-search/) | Article link; code snippets are not repackaged as a tested application. |
| [Harden a systemd Service: Least-Privilege Settings and a Safe Test Lab](https://linuxsme.com/2026/12/07/harden-systemd-service-least-privilege-safe-lab/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux Journalctl Retention: Configure, Inspect, and Safely Vacuum systemd Logs](https://linuxsme.com/2026/12/08/linux-journalctl-retention-inspect-vacuum-systemd-logs/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux PSI: Diagnose CPU, Memory and I/O Pressure](https://linuxsme.com/2026/12/13/linux-psi-cpu-memory-io-pressure/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux Inode Exhaustion: Diagnose Before Deleting](https://linuxsme.com/2026/12/27/linux-inode-exhaustion-diagnosis/) | Article link; code snippets are not repackaged as a tested application. |
| [systemd 203/EXEC: Diagnose the Executable, Interpreter and Mount](https://linuxsme.com/2026/12/11/systemd-203-exec-path-interpreter-diagnosis/) | Article link; code snippets are not repackaged as a tested application. |
| [systemd 200/CHDIR: Fix WorkingDirectory Without Hiding a Missing Mount](https://linuxsme.com/2026/12/12/systemd-200-chdir-working-directory/) | Article link; code snippets are not repackaged as a tested application. |
| [systemd 217/USER: Repair Service Identity Without Creating the Wrong Account](https://linuxsme.com/2026/12/13/systemd-217-user-credentials/) | Article link; code snippets are not repackaged as a tested application. |
| [Start Request Repeated Too Quickly: Recover a systemd Service Once, Safely](https://linuxsme.com/2026/12/23/systemd-start-request-repeated-too-quickly/) | Article link; code snippets are not repackaged as a tested application. |
| [systemd Startup Timeout: Fix the Readiness Contract Before Raising the Limit](https://linuxsme.com/2026/12/24/systemd-startup-timeout-readiness/) | Article link; code snippets are not repackaged as a tested application. |
| [Dependency Failed for a systemd Service: Repair the Prerequisite, Not the Symptom](https://linuxsme.com/2026/12/25/systemd-dependency-failed-required-unit/) | Article link; code snippets are not repackaged as a tested application. |
| [SELinux AVC Read Denied: Repair File Labels Without Disabling Enforcement](https://linuxsme.com/2026/12/26/selinux-avc-read-denial-file-labels/) | Article link; code snippets are not repackaged as a tested application. |
| [SELinux name_bind Denied: Label an Approved Port Without Breaking Another Service](https://linuxsme.com/2026/12/27/selinux-name-bind-port-label/) | Article link; code snippets are not repackaged as a tested application. |
| [semanage: Command Not Found on RHEL—Find the Correct Provider Before Installing](https://linuxsme.com/2026/12/28/rhel-semanage-command-not-found/) | Article link; code snippets are not repackaged as a tested application. |
| [No Space Left on Device with Free Disk Space: Find the Actual Application Limit](https://linuxsme.com/2026/12/29/linux-enospc-application-path-not-root/) | Article link; code snippets are not repackaged as a tested application. |
| [Read-Only File System on Linux: Separate Mount Policy from Storage Failure](https://linuxsme.com/2026/12/30/linux-read-only-filesystem-safe-recovery/) | Article link; code snippets are not repackaged as a tested application. |
| [SSH Permission Denied (publickey) on Linux: Trace the Exact Key and Account](https://linuxsme.com/2026/12/31/ssh-permission-denied-publickey-linux/) | Article link; code snippets are not repackaged as a tested application. |
| [Temporary Failure in Name Resolution in Python and Docker: Diagnose the Actual Runtime](https://linuxsme.com/2026/12/11/temporary-failure-name-resolution-python-docker-runtime/) | Article link; code snippets are not repackaged as a tested application. |
| [How to Use an OpenMediaVault NAS Share When Your Office VPN Is Connected](https://linuxsme.com/2026/12/16/how-to-use-openmediavault-nas-share-when-office-vpn-connected/) | Article link; code snippets are not repackaged as a tested application. |
| [Fix Laptop Overheating While Running GNS3 and Virtual Machines](https://linuxsme.com/2026/12/16/quick-fix-laptop-overheat-due-to-virtualization-gns3-like-tools/) | Article link; code snippets are not repackaged as a tested application. |
| [How to Decode or Convert a VM UUID in Oracle VM: Find the Right Virtual Machine Safely](https://linuxsme.com/2026/12/16/how-to-decode-or-convert-uuid-of-vm-under-ovm/) | Article link; code snippets are not repackaged as a tested application. |

### Cloud & DevOps

| Original solution/tutorial | Coverage here |
| --- | --- |
| [Monitor a Linux VM with Prometheus and Node Exporter](https://linuxsme.com/2026/12/03/monitor-linux-vm-prometheus-node-exporter/) | Article link; code snippets are not repackaged as a tested application. |
| [Plan Terraform State Backups and Recovery Before a Cloud Change](https://linuxsme.com/2026/12/03/terraform-state-backup-recovery-cloud/) | Article link; code snippets are not repackaged as a tested application. |
| [Cloudflare R2 for WordPress: External Storage, Custom Domains, and Costs](https://linuxsme.com/2026/12/04/cloudflare-r2-wordpress-external-storage-custom-domain-cost/) | Article link; conceptual/workflow guide, no runnable source bundle. |
| [Amazon S3 vs Cloudflare R2 for WordPress: Which Should You Choose?](https://linuxsme.com/2026/12/04/amazon-s3-vs-cloudflare-r2-wordpress/) | Article link; conceptual/workflow guide, no runnable source bundle. |
| [Deploy a Static Site to Amazon S3 with GitHub Actions OIDC](https://linuxsme.com/2026/12/04/github-actions-aws-oidc-s3-static-site-deploy/) | Article link; code snippets are not repackaged as a tested application. |
| [Terraform Drift Detection: A Safe Review-First Workflow](https://linuxsme.com/2026/12/04/terraform-drift-detection-review-first-workflow/) | Article link; code snippets are not repackaged as a tested application. |
| [Automate WordPress Publishing with Cloudflare Workers and R2](https://linuxsme.com/2026/12/05/cloudflare-workers-wordpress-auto-publishing-r2/) | Article link; code snippets are not repackaged as a tested application. |
| [AWS Budgets with the CLI: Create Monthly Cost Alerts and a Response Runbook](https://linuxsme.com/2026/12/07/aws-budgets-cli-monthly-cost-alert/) | Article link; code snippets are not repackaged as a tested application. |
| [OCI Network Security Groups: Audit Rules and Reduce Unnecessary Exposure](https://linuxsme.com/2026/12/08/oci-network-security-groups-audit-rules-reduce-exposure/) | Article link; code snippets are not repackaged as a tested application. |
| [Audit S3 Exposure with IAM Access Analyzer](https://linuxsme.com/2026/12/13/audit-s3-exposure-iam-access-analyzer/) | Article link; code snippets are not repackaged as a tested application. |
| [AWS Tag Audits: Understand Inventory Blind Spots](https://linuxsme.com/2026/12/27/aws-tag-audit-inventory-blind-spots/) | Article link; code snippets are not repackaged as a tested application. |
| [Clean Up Abandoned S3 Multipart Uploads with a Scoped Lifecycle Rule](https://linuxsme.com/2026/12/14/s3-abort-incomplete-multipart-uploads-lifecycle/) | Article link; code snippets are not repackaged as a tested application. |
| [Can I Host Production WordPress on OCI Free Tier? A Practical Setup and Recovery Guide](https://linuxsme.com/2026/12/16/can-i-host-prod-wordpress-on-oci-free-tier/) | Article link; code snippets are not repackaged as a tested application. |

### Automation & Python

| Original solution/tutorial | Coverage here |
| --- | --- |
| [Human-Reviewed Ansible: A Safe Change Approval Workflow](https://linuxsme.com/2026/12/03/human-reviewed-ansible-change-approval-workflow/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a Report-Only Linux Account Audit in Python](https://linuxsme.com/2026/12/03/python-linux-account-audit-report-only/) | Article link; code snippets are not repackaged as a tested application. |
| [Monitor TLS Certificate Expiry with a Python Script and systemd Timer](https://linuxsme.com/2026/12/04/python-tls-certificate-expiry-monitor-systemd/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a Python File Integrity Checker with SHA-256](https://linuxsme.com/2026/12/04/python-sha256-file-integrity-checker-manifest/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a Read-Only Kubernetes Capacity Report with Python](https://linuxsme.com/2026/12/05/python-kubernetes-capacity-report-read-only/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a Python JSONL Incident Timeline: Validate Events and Normalize Time](https://linuxsme.com/2026/12/07/python-jsonl-incident-timeline-validate-normalize/) | Article link; code snippets are not repackaged as a tested application. |
| [Ansible Linux Patching Preflight: Check Disk, Repositories, and Reboot State](https://linuxsme.com/2026/12/08/ansible-linux-patching-preflight-disk-repositories-reboot/) | Article link; code snippets are not repackaged as a tested application. |
| [Schedule WordPress Posts Automatically: A Verified Seven-Day Publishing Workflow](https://linuxsme.com/2026/12/09/schedule-wordpress-posts-automatically-verified-publishing-workflow/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a Safe Python Journal Health Report with journalctl JSON](https://linuxsme.com/2026/12/14/python-journalctl-json-health-report/) | Article link; code snippets are not repackaged as a tested application. |

### AI Engineering

| Original solution/tutorial | Coverage here |
| --- | --- |
| [AI for Linux System Administration: A Practical Guide](https://linuxsme.com/2025/12/19/how-ai-is-transforming-linux-administration-today/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a RAG Assistant for Linux Runbooks: Retrieval and Evaluation](https://linuxsme.com/2026/12/03/rag-assistant-linux-runbooks-retrieval-evaluation/) | Article link; conceptual/workflow guide, no runnable source bundle. |
| [Build a RAG Assistant in Python with SQLite: Full Project](https://linuxsme.com/2026/12/03/python-rag-runbook-assistant-sqlite-project/) | Article link; code snippets are not repackaged as a tested application. |
| [Run a RAG Assistant Locally on Linux: Ollama, Python, and SQLite](https://linuxsme.com/2026/12/03/rag-assistant-local-ollama-python-sqlite/) | Article link; code snippets are not repackaged as a tested application. |
| [Evaluate a Local LLM with a Small Repeatable Test Set](https://linuxsme.com/2026/12/03/evaluate-local-llm-repeatable-test-set/) | Article link; code snippets are not repackaged as a tested application. |
| [Context Engineering for AI Agents: A Practical Beginner’s Guide (Part 1)](https://linuxsme.com/2026/12/04/context-engineering-for-ai-agents-practical-guide/) | Article link; conceptual/workflow guide, no runnable source bundle. |
| [Build a Local Read-Only MCP Server for Linux Service Health](https://linuxsme.com/2026/12/04/local-read-only-mcp-server-linux-service-health/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP Server Projects, Part 1: Read Live Linux Metrics with Python](https://linuxsme.com/2026/12/04/mcp-live-linux-host-metrics-python-server/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP Server Projects, Part 2: Real-Time Updates with Resource Subscriptions](https://linuxsme.com/2026/12/04/mcp-resource-subscriptions-realtime-sprint-board/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP Server Projects, Part 3: Restart a Linux Service Only After Human Approval](https://linuxsme.com/2026/12/04/mcp-human-approved-systemd-restart/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP for Linux System Administrators: A Practical Guide and Safe Python Server](https://linuxsme.com/2026/12/04/mcp-for-linux-system-administrators-safe-python-server/) | Article link; code snippets are not repackaged as a tested application. |
| [Common MCP Server Problems and Fixes: A Linux Admin Troubleshooting Guide](https://linuxsme.com/2026/12/04/mcp-server-troubleshooting-common-errors-fixes/) | Article link; code snippets are not repackaged as a tested application. |
| [Ollama Structured Outputs with Pydantic: A Practical Python Guide](https://linuxsme.com/2026/12/04/ollama-structured-outputs-pydantic-python-incident/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP Protocol Lifecycle Explained: JSON-RPC, Initialize, and Stateless Discovery (Part 2)](https://linuxsme.com/2026/12/04/mcp-lifecycle-jsonrpc-initialize-stateless-discovery/) | Article link; code snippets are not repackaged as a tested application. |
| [AI Context Files in Organizations: Handling, Backup, Restore, and Troubleshooting](https://linuxsme.com/2026/12/05/ai-context-files-organization-backup-restore-troubleshooting/) | Article link; code snippets are not repackaged as a tested application. |
| [Design a Context Contract for AI Agents: Goals, Boundaries, and Evidence (Part 2)](https://linuxsme.com/2026/12/05/context-contract-ai-agents-goals-boundaries-part-2/) | Article link; code snippets are not repackaged as a tested application. |
| [Run AI Models Without a GPU: Remote GPU Services, VMs, and Grok](https://linuxsme.com/2026/12/05/run-ai-models-without-gpu-remote-gpu-service-vm-grok/) | Article link; code snippets are not repackaged as a tested application. |
| [Host Your Own GPU AI API: Ubuntu, vLLM, LiteLLM, and Cloudflare](https://linuxsme.com/2026/12/05/host-your-own-gpu-ai-api-ubuntu-vllm-litellm/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP Mastery Part 3: Build a Local Python SDK v2 Stdio Server](https://linuxsme.com/2026/12/07/mcp-python-sdk-v2-local-stdio-server-linux-admins-part-3/) | Article link; code snippets are not repackaged as a tested application. |
| [Context Engineering Part 3: Sources, Provenance, and Trust Boundaries](https://linuxsme.com/2026/12/07/context-engineering-sources-provenance-trust-boundaries-part-3/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP Server Security Part 4: Validate Inputs and Enforce Least Privilege](https://linuxsme.com/2026/12/08/mcp-server-security-part-4-input-validation-least-privilege/) | Article link; code snippets are not repackaged as a tested application. |
| [Context Engineering Part 4: Build a Reliable Context Assembly Pipeline](https://linuxsme.com/2026/12/08/context-engineering-context-assembly-pipeline-part-4/) | Article link; code snippets are not repackaged as a tested application. |
| [Test RAG Prompt Injection Locally: Python and Ollama Security Lab](https://linuxsme.com/2026/12/08/rag-prompt-injection-testing-python-ollama-security-lab/) | Article link; code snippets are not repackaged as a tested application. |
| [Context Engineering Part 5: Token Budgets and Context Windows](https://linuxsme.com/2026/12/08/context-engineering-token-budget-context-window-python-part-5/) | Article link; code snippets are not repackaged as a tested application. |
| [Context Engineering Part 6: Markdown Chunking with Provenance](https://linuxsme.com/2026/12/09/context-engineering-markdown-chunking-provenance-python-part-6/) | Article link; code snippets are not repackaged as a tested application. |
| [MCP Mastery Part 4: Design Safe Tools with Schemas and Structured Results](https://linuxsme.com/2026/12/14/mcp-tools-schemas-validation-structured-results-part-4/) | Article link; code snippets are not repackaged as a tested application. |
| [Configure Open WebUI with Groq: A Docker Guide for Linux Administrators](https://linuxsme.com/2026/12/15/configure-open-webui-groq-docker-linux/) | Article link; code snippets are not repackaged as a tested application. |
| [Use a Windows Laptop to Chat with an LLM on a Vast.ai GPU](https://linuxsme.com/2026/12/15/windows-vastai-remote-llm-openwebui-ollama/) | Article link; code snippets are not repackaged as a tested application. |
| [Textbook PDF to Exam Prep Pack with AI Agents and Python](https://linuxsme.com/2026/12/23/textbook-pdf-to-exam-prep-ai-agents-python/) | Article link; code snippets are not repackaged as a tested application. |

### Projects & Learning Journal

| Original solution/tutorial | Coverage here |
| --- | --- |
| [Build an AI Engineering Portfolio with a Technical Learning Journal](https://linuxsme.com/2026/12/03/ai-engineering-portfolio-technical-learning-journal/) | Article link; code snippets are not repackaged as a tested application. |
| [Turn Weekly Linux Lab Work into a Reproducible Engineering Log](https://linuxsme.com/2026/12/03/weekly-linux-lab-reproducible-engineering-log/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a Local Kubernetes App Lab with kind: A Reproducible Learning Project](https://linuxsme.com/2026/12/04/kind-local-kubernetes-python-app-learning-lab/) | Article link; code snippets are not repackaged as a tested application. |
| [Test Linux Backups with a Restic Restore Drill](https://linuxsme.com/2026/12/04/restic-backup-restore-drill-linux-lab/) | Article link; code snippets are not repackaged as a tested application. |
| [Kubernetes Resource Scheduling Lab with kind: Requests, Limits, and Pending Pods](https://linuxsme.com/2026/12/05/kind-kubernetes-resource-scheduling-requests-limits-lab/) | Article link; code snippets are not repackaged as a tested application. |
| [OpenTelemetry Python Tracing Lab: Instrument a Flask API](https://linuxsme.com/2026/12/07/opentelemetry-python-flask-tracing-lab/) | Article link; code snippets are not repackaged as a tested application. |
| [Build a Linux Change Validation Toolkit: Capture Before-and-After Evidence](https://linuxsme.com/2026/12/08/linux-change-validation-toolkit-before-after-evidence/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux Network Latency Lab with tc netem](https://linuxsme.com/2026/12/13/linux-network-latency-lab-tc-netem/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux Permission Lab: Why Readable Files Still Fail](https://linuxsme.com/2026/12/27/linux-permission-lab-directory-traversal/) | Article link; code snippets are not repackaged as a tested application. |
| [Codex Remote Windows SSH: Port 2222 Setup and Troubleshooting](https://linuxsme.com/2026/12/10/codex-remote-windows-ssh-port-2222-troubleshooting/) | Article link; code snippets are not repackaged as a tested application. |
| [Linux DNS Troubleshooting Lab: Trace a Lookup from NSS to DNS](https://linuxsme.com/2026/12/14/linux-dns-troubleshooting-nss-resolver-dig-lab/) | Article link; code snippets are not repackaged as a tested application. |


## Content separation

The repository stores implementation files and distinct package-oriented instructions, not copied blog article bodies, screenshots, downloaded site mirrors or full-guide HTML/Markdown. Articles use their clean original LinuxSME permalinks. Links identify the original walkthrough; they are not a promise about search-engine indexing, rankings or canonical selection.

The existing root README and its weekly index updater/workflow are preserved unchanged. This is a one-time historical source backfill, not a newly installed recurring publisher.

## Contribution and licensing

Keep project changes focused and attach tests/evidence where appropriate. Original supplied licenses and attribution remain with their packages. A source ZIP with no license is clearly labeled; this repository does not invent an umbrella license or claim extra reuse rights.
