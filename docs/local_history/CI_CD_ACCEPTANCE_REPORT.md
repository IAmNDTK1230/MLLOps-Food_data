# Foody Intelligence — CI/CD acceptance report

Date: 2026-11-25. **Decision: BLOCKED_FIXES_REMAIN.** Local source checks are green; this is not permission to push, release, deploy or claim new cloud acceptance.

## Current source results

Fresh Ruff baseline **3639 → 0 findings**, full configured rule scope, no new baseline exclusions. Python compilation: **474 files**. YAML/config parsing: **13 mappings**. Pytest: **426 passed / 0 failed / 0 skipped**. CI dependencies installed in the separate existing .venv-ci; pip check passed. All reported final PASS results below were rerun after their relevant fixes; intermediate failed trials remain in local logs and are not counted as PASS.

Both dbt projects parse: legacy CSV foundation 20 models / 109 declared tests; canonical cloud project six models / 13 declared tests. Actual canonical dbt compile passed with dummy credentials and process-wide network denial. All 26 model projections/dependencies validate against checked-in RAW DDL. No Snowflake build or data tests ran. Legacy incremental compile failed offline because adapter connection state is unavailable; it is not mislabeled as a successful full compile.

Six Compose configurations passed, including enabled Airflow/cloud profiles. Demo database DNS is postgres and backend/PostgreSQL share a network. Static COPY checks passed for six source-root Dockerfiles; two portable Dockerfiles require the generated release context. Docker Engine is unavailable, so no image build or smoke PASS is claimed.

## Exact final execution table

Python commands use `$py = (Resolve-Path '.venv-ci/Scripts/python.exe').Path` from this project. Full argv arrays and durations are preserved in logs/final_ci/final_results.json.

| Test | Result | Executed command | Exit | Evidence | Limitation |
|---|---|---|---:|---|---|
| ruff | PASS | `& $py -m ruff check src app dags scripts tests experiments/scripts` | 0 | logs/final_ci/ruff.log (`<MAIN_ROOT>/logs/final_ci/ruff.log`; historical local evidence, not bundled in Git) | Scoped local validation only |
| compile_configs | PASS | `& $py -m scripts.ci.compile_configs` | 0 | logs/final_ci/compile_configs.log (`<MAIN_ROOT>/logs/final_ci/compile_configs.log`; historical local evidence, not bundled in Git) | Scoped local validation only |
| pytest | PASS | `& $py -m scripts.ci.run_tests` | 0 | logs/final_ci/pytest.log (`<MAIN_ROOT>/logs/final_ci/pytest.log`; historical local evidence, not bundled in Git) | Synthetic/mocked source-only tests; not model or cloud quality |
| pip_check | PASS | `& $py -m pip check` | 0 | logs/final_ci/pip_check.log (`<MAIN_ROOT>/logs/final_ci/pip_check.log`; historical local evidence, not bundled in Git) | Scoped local validation only |
| dbt_parse | PASS | `& $py -m scripts.ci.parse_dbt` | 0 | logs/final_ci/dbt_parse.log (`<MAIN_ROOT>/logs/final_ci/dbt_parse.log`; historical local evidence, not bundled in Git) | Scoped local validation only |
| dbt_compile_canonical | PASS | `& $py -m scripts.ci.parse_dbt --action compile --project dbt_foody/foody_analytics` | 0 | logs/final_ci/dbt_compile_canonical.log (`<MAIN_ROOT>/logs/final_ci/dbt_compile_canonical.log`; historical local evidence, not bundled in Git) | Canonical project only; denied network; legacy incremental compile separately blocked |
| dbt_contracts | PASS | `& $py -m scripts.ci.dbt_contracts` | 0 | logs/final_ci/dbt_contracts.log (`<MAIN_ROOT>/logs/final_ci/dbt_contracts.log`; historical local evidence, not bundled in Git) | Scoped local validation only |
| compose_config | PASS | `docker compose --env-file .env.demo.example -f docker-compose.yml -f docker-compose.devops.yml -f docker-compose.demo.yml config --quiet --no-env-resolution` | 0 | logs/final_ci/compose_config.log (`<MAIN_ROOT>/logs/final_ci/compose_config.log`; historical local evidence, not bundled in Git) | Scoped local validation only |
| docker_contexts | PASS | `& $py -m scripts.ci.docker_static` | 0 | logs/final_ci/docker_contexts.log (`<MAIN_ROOT>/logs/final_ci/docker_contexts.log`; historical local evidence, not bundled in Git) | Scoped local validation only |
| compose_matrix | PASS | `& $py -m scripts.ci.compose_matrix` | 0 | logs/final_ci/compose_matrix.log (`<MAIN_ROOT>/logs/final_ci/compose_matrix.log`; historical local evidence, not bundled in Git) | Configuration only, not service startup |
| candidate_secret_scan | PASS | `& $py scripts/ci/commit_guard.py` | 0 | logs/final_ci/candidate_secret_scan.log (`<MAIN_ROOT>/logs/final_ci/candidate_secret_scan.log`; historical local evidence, not bundled in Git) | Current eligible source only; signature/known-value scan is not arbitrary-secret proof |
| git_history_scan | BLOCKED | `& $py scripts/ci/commit_guard.py --history` | 2 | logs/final_ci/git_history_scan.log (`<MAIN_ROOT>/logs/final_ci/git_history_scan.log`; historical local evidence, not bundled in Git) | No original .git; no historical credential clearance |
| docker_engine | BLOCKED | `docker version --format '{{.Server.Version}}'` | 1 | logs/final_ci/docker_engine.log (`<MAIN_ROOT>/logs/final_ci/docker_engine.log`; historical local evidence, not bundled in Git) | Linux engine pipe unavailable |
| docker_image_build | SKIPPED | `docker build -f Dockerfile.api .` | — | logs/final_ci/docker_engine.log (`<MAIN_ROOT>/logs/final_ci/docker_engine.log`; historical local evidence, not bundled in Git) | Not executed; Engine unavailable |
| docker_image_smoke | SKIPPED | `docker run --rm --network none '<isolated-api-image>'` | — | logs/final_ci/docker_engine.log (`<MAIN_ROOT>/logs/final_ci/docker_engine.log`; historical local evidence, not bundled in Git) | Not executed; Engine unavailable |
| protected_artifacts | PASS | `& $py -m scripts.ci.protected_assets after` | 0 | logs/final_ci/protected_artifacts.log (`<MAIN_ROOT>/logs/final_ci/protected_artifacts.log`; historical local evidence, not bundled in Git) | Final-check window; earlier telemetry incident disclosed; live DB not queried |

Additional actual attempt: legacy `python -m scripts.ci.parse_dbt --action compile` returned 1 for dbt/ (connection never acquired), while the canonical project returned 0. Evidence: logs/ci_dbt/dbt/compile.log and canonical compile.log. Ordinary CI runs canonical compile only, plus parse/projection checks for both. No production credentials were used to bypass the offline limitation.

## Five-job CI and controlled CD

.github/workflows/ci.yml now separates source-security, python-quality, unit-regression, dbt-validation and docker-validation. Push branches are explicitly main, develop, dev/**, feature/**, fix/**, ci/** and release/**; PR/manual triggers are present. Ruff is a mandatory full-scope check. JUnit is uploaded by a pinned action. The Docker job builds a uniquely SHA-tagged API image and checks routes/degraded no-model readiness inside an isolated ephemeral container; it never starts the full LLM stack or mounts accepted resources. These hosted jobs were **not executed** in this extraction.

.github/workflows/manual-review.yml is dispatch-only, exact reviewed SHA, explicit Environment choice and confirmation, main/release branch gate. It has no release/deploy implementation or credentials. GitHub reviewer/branch protections remain BLOCKED because no actual repository was found. Names alone do not configure Environment approvals.

## Preservation and incident boundary

122 protected files match their before/after **final-check-window** hashes. Served model and ZIP hashes also match the independently retained pre-audit values; both accepted QLoRA adapter files match their historical manifest hashes. Database dump, RAG/index bytes, historical experiment manifests/evaluations, figures and Airflow metastore are covered by the local inventory. This is not a live PostgreSQL/Snowflake row-fingerprint query. No cloud write, deployment, training, GPU inference, replay, indexing or W&B API call was performed.

**Unintended local telemetry writes occurred before the guard was hardened.** There are 22 test-pattern events in state/llmops.sqlite during the recorded task window. Python's file-open hook did not intercept SQLite C-level opens. The native SQLite Path/URI guard and temporary telemetry redirection now pass tests; the ledger is unchanged across the final guarded checks. There is no verified pre-task ledger snapshot, so no rows were deleted or silently restored. The pending owner review of this incident prevents claiming zero unintended local-state changes. PostgreSQL canonical data and Airflow production state were not used for those test events.

Portable ZIP: 2944695033 bytes; SHA256 `f0f203a5d5e5b27af8abdb73c18130b307fbad3d1d67c9d11d034205c3d30acd`. It was not rebuilt or extracted. Read-only archive directory inspection confirmed generated portable dependency lockfiles are included.

## Remaining gates

- BLOCKED: genuine original Git checkout, tracked/staged inventory, branch, remote and reachable-history secret audit.
- BLOCKED: local LLMOps test-telemetry incident review; no destructive cleanup authorized or performed.
- BLOCKED/SKIPPED: Docker Engine/build/smoke and actual hosted GitHub Actions.
- BLOCKED: account-side GitHub Environment and branch protection verification.
- NOT RUN: production deployment, live cloud reconciliation/build, full model startup and new model-quality tests.

Dependency consistency is not a complete vulnerability audit. Passing source tests is not Release Ready, Deployment Approved or Cloud Acceptance PASS. Scientific findings remain historical and unchanged: SQL-v1 invalid, corrected SQL-v2 strict 0/24 for all three conditions, Sales 25/25, Cross 24/25, unresolved C19, no statistically established Hybrid superiority.

## Deliverables

- FINAL_GIT_PRECOMMIT_AUDIT.md (`<MAIN_ROOT>/docs/local_history/FINAL_GIT_PRECOMMIT_AUDIT.md`; historical local evidence, not bundled in Git)
- [CI_CD_ACCEPTANCE_REPORT.md](CI_CD_ACCEPTANCE_REPORT.md)
- [DBT_MODEL_CONTRACT_AUDIT.md](DBT_MODEL_CONTRACT_AUDIT.md)
- RUFF_REMEDIATION_REPORT.md (`<MAIN_ROOT>/docs/local_history/RUFF_REMEDIATION_REPORT.md`; historical local evidence, not bundled in Git)
- DOCKER_BUILD_VERIFICATION.md (`<MAIN_ROOT>/docs/local_history/DOCKER_BUILD_VERIFICATION.md`; historical local evidence, not bundled in Git)
- [GITHUB_DEPLOYMENT_SAFETY.md](../cicd/GITHUB_DEPLOYMENT_SAFETY.md)
- [REPRODUCIBILITY_GUIDE.md](../../REPRODUCIBILITY_GUIDE.md)
- [GITHUB_COMMIT_AND_PUSH_GUIDE_VI.md](../cicd/GITHUB_COMMIT_AND_PUSH_GUIDE_VI.md)
