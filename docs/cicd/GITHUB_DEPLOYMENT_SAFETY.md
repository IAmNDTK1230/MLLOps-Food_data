# Foody Intelligence — GitHub deployment safety

Date: 2026-11-25. No GitHub settings, releases, cloud resources or deployments were changed.

## Automatic CI

.github/workflows/ci.yml defines five independent jobs: source-security, python-quality, unit-regression, dbt-validation and docker-validation. Triggers are PR, manual dispatch and pushes to main/develop/dev/**/feature/**/fix/**/ci/**/release/**. Owners must approve this branch policy for the genuine repository.

All jobs use hosted CPU runners and contents:read. Actions are pinned to full official commit SHAs. Checkout credential persistence is disabled. The security job requests full history; the scanner reports actual fetched refs and rejects shallow history as BLOCKED. Coverage is limited to reachable fetched objects, never unfetched branches/tags or purged/unreachable remote history. Artifacts contain JUnit results, not private datasets, environments, raw inference payloads or model weights.

There is no pull_request_target, self-hosted production runner, cloud secret injection, OIDC write token, cloud migration, canonical seed, S3 write, W&B upload, training command, production dbt build or automatic deployment in ordinary CI. No continue-on-error hides mandatory failures. Dependabot proposes weekly action/pip updates; no automatic merge is configured. pip check is dependency consistency, not a full CVE audit.

Tests deny external network and heavyweight model/cloud SDK loading. Protected runtime assets appear absent; direct reads/writes and native SQLite access are guarded. Telemetry is directed to per-test temporary SQLite databases. See the disclosed earlier telemetry incident in FINAL_GIT_PRECOMMIT_AUDIT.md; the final guard does not erase that event.

## Manual approval checkpoint

.github/workflows/manual-review.yml is workflow_dispatch only. It requires a reviewed exact commit SHA matching the dispatched commit, explicit release-review or production-review selection, the confirmation REVIEW_ONLY_NO_EXECUTION, and main or release/* as the dispatched branch. It references the selected GitHub Environment. Execution remains disabled: there are no publication/deployment commands or credentials, even after the checkpoint is approved.

A YAML environment name alone does not establish required-reviewer protection. No repository/remote was found, so server-side settings are BLOCKED. Before enabling real release/deploy work, a repository administrator must configure required reviewers, prevent self-review, restrict environment branches/tags, disable bypass where supported, protect main, require successful CI checks and review the artifact/source SHA. Do not add AWS/Snowflake secrets merely to make code CI pass. Where the repository plan lacks these protections, keep deployment execution disabled until an equivalent reviewed control exists.

## Distinct statuses

- CI PASS: the relevant code checks actually passed on that source/commit.
- Release Ready: required images/artifacts and startup were actually verified.
- Deployment Approved: an authorized person approved a defined deployment.
- Cloud Acceptance PASS: authorized live cloud checks actually succeeded.

None implies the next. This task achieved local source-check results only; no hosted run or deployment approval is claimed. Docker image verification remains skipped. Historical 19/19 Snowflake results and scientific benchmark findings are not new CI evidence.

Primary references: [GitHub Environment protection](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments), [reviewing deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments), [dbt parse](https://docs.getdbt.com/reference/commands/parse).
