# GITHUB INTEGRATION ACCEPTANCE

Date: 2026-11-26 (Asia/Saigon). Branch `feature/foody-cicd-integration`, uncommitted index/worktree on base `65eadd438885bf0ca0732431c2f661e49a116d2d`.

**Local integrated source checks PASS; hosted GitHub CI NOT RUN; live deployment acceptance BLOCKED.** All results below ran from the genuine checkout, using the existing external Python 3.12 CI virtual environment. They are fresh checkout executions, not carried-over extracted-source statuses. This is not a fresh dependency installation on another machine.

| Check | Result | Actual evidence / boundary |
|---|---|---|
| Ruff | PASS | Full src/app/dags/scripts/tests/experiments/scripts scope, zero findings |
| Python compilation/configs | PASS | 488 files, 14 YAML mappings |
| Model-free pytest | PASS | 433 passed, 0 failed, 0 skipped; denied network/cloud/model imports and temp telemetry |
| New monitoring tests | PASS | Three observer/selector/placeholder regressions, also included in the 433 suite |
| pip check | PASS | Existing CI environment consistent; not an all-package vulnerability scan or fresh install |
| dbt parse | PASS | Both projects, dummy credentials and process-wide network denial |
| dbt contracts | PASS | 26 models across two projects, offline RAW DDL projection checks |
| Canonical dbt compile | PASS | dbt_foody/foody_analytics, no introspection/cache population/network |
| Compose | PASS | Six configuration cases; no service startup; templates and isolated environment |
| Docker static | PASS | Six source-root contexts; two portable contexts require generated release artifacts |
| CI API image build | PASS | Isolated tag foody-ci-api:integration-65eadd4, no push |
| CI API smoke | PASS | No network, no ports/accepted mounts; OpenAPI loads and absent-model health honestly returns 503 |
| Workflow syntax | PASS | All three workflows parsed with actionlint 1.7.7; release permissions covered by unit test |
| Staged content / reachable history | PASS within scan coverage | Final 600-path index scan plus 480 historical blobs, no findings; see final local scan receipt |
| Preserved artifact checks | PASS within metadata boundary | Original protected size/mtime inventory and ledger hash unchanged; no accepted volume mounts or writes |
| Hosted GitHub Actions | NOT RUN | No push or workflow dispatch; job/service behavior on GitHub not claimed |
| Protected Environment / branch rules | BLOCKED | Owner must configure and verify actual settings |
| Full model stack / cloud data quality build | NOT TESTED | No training/inference/cloud writes/dbt build, no production deployment |
| Post-deployment live metrics | BLOCKED | Accepted stack remains stopped; source/image deployment requires separate authorization |

Image size: 1,240,917,140 bytes; ID `sha256:6689768e33c8c634f327ec441c6adf31ea3f1a04ee85c381e8a971ecac076164`. This image tests the lightweight src.api sentiment service and degraded readiness only, not the complete app.api RAG/BI/model stack. Its label includes the base prefix; no new integration commit exists. Model versions were not changed or loaded.

Initial failed trials are not counted as passes: missing semantic fixture, a Windows default-encoding error while preparing its first copy, and environment-dependent import sorting were corrected and rerun. The original semantic expectations were not loosened. The initial staged whitespace check was corrected without changing SQL tokens/license wording. The final results table refers to successful reruns. Prior Docker/Grafana sample-query passes remain historical evidence, not fresh live results.

Raw commands, exit codes and logs are in ignored `logs/github_integration_final_20261126/` in the original extracted project. The actual checkout also retains its own ignored dbt/JUnit/config outputs. No logs or private runtime artifacts are staged. The explicit allowlist and staged-index receipt establish what is proposed for commit; no commit, push, merge, tag, publish or deploy occurred.
