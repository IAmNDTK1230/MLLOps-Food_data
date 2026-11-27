# GITHUB INTEGRATION DIFF REVIEW

Date: 2026-11-26 (Asia/Saigon). Branch `feature/foody-cicd-integration`, uncommitted index/worktree on base `65eadd438885bf0ca0732431c2f661e49a116d2d`.

**Source integration: READY FOR OWNER REVIEW. No commit or push.**

The genuine checkout is `<LOCAL_PATH>`. The remote is `https://github.com/IAmNDTK1230/MLLOps-Food_data`; its default branch is main. A fresh read-only remote recheck confirmed the same base. The verified no-checkout clone was empty apart from `.git`; materializing its 398 tracked source files produced a clean worktree before branch creation. Existing user work was not overwritten and the 10-commit history remains intact.

## Scope and explicit allowlist

The final intended staged diff is **484 added, 116 modified, 0 deleted files (600 total)**, including these five final reports and `docs/cicd/GITHUB_INTEGRATION_ALLOWLIST.json`. The exact per-file rationale/hash list is in that manifest; actual index OIDs and full name/status/numstat review are retained in ignored audit evidence. No wildcard staging or blanket copy was used. Review granularity is source policy, dependencies, configuration boundaries and regression contracts; this is not a claim of exhaustive manual security proof for every line.

Included: application libraries and API/BI/Ordering entrypoints; CI helpers and model-free tests; scheduled DAG source; dbt SQL/contracts; Docker/Compose definitions; Prometheus/Grafana provisioning; versioned prompts; CLI/training/evaluation recipes and research configurations; source runbooks and environment templates. Research recipes were compiled, not trained or executed. The 606 prior local-only candidates were not copied blindly: historical/generated experiment output, binary documents, private datasets and other out-of-scope artifacts were omitted.

Excluded: real `.env` and private config, customer datasets, canonical exports, PostgreSQL dumps/databases, model binaries/checkpoints/GGUF/adapters, RAG indexes, Docker volumes, W&B cache/run output, logs and ZIPs. The source checkout has external runtime artifact references by design; it is not a self-contained runnable full-model release. The accepted portable ZIP and installation remain external and untouched.

**282 existing tracked files are byte-preserved** relative to the initial materialized checkout. This includes remote-only legacy streaming/IaC/DVC/reports and empty artifact directory markers. No remote-only file was overwritten except the explicitly approved `.github/workflows/release.yml`. The CMD launcher is semantically identical to the local one and retains its original checkout bytes; it is not an added file.

## Dependency and integration review

- Static AST review found **0 unresolved absolute imports** under local roots src/app/scripts/experiments within the reviewed source set plus preserved remote files. Dynamic imports and every optional external service are not proven by this check.
- Every source-root Dockerfile COPY input exists. Six Compose configurations resolve; PostgreSQL DNS is postgres and the backend shares its network. Portable Dockerfiles retain their documented generated-release-context dependency.
- A required 32-case analytical semantic protocol was added after the first checkout regression exposed its omission. Production restaurant IDs, numeric expected database results and as-of fields were excluded from the checkout copy. Questions and operation/period expectations remain identical UTF-8 text. This is a semantic unit-test fixture, not a replacement dataset or new model result. The original protocol remains unchanged in the extracted project.
- Ruff classified W&B imports differently without the extraction's runtime folders. Explicit first/third-party classification and import sorting corrected four files. No W&B SDK call was executed and no experiment evidence changed.
- The actual tracked audit exposed seven pre-existing empty `.gitkeep` markers under private artifact directories. The guard now permits only empty marker content; nonempty staged content is rejected and covered by regression tests. Private artifact policy remains intact.
- New UI/RAG observer and release/marker tests are included in ordinary model-free CI. The targeted Review placeholder is in Cross Analysis, not the separate Ask Review AI field; revenue handling and routing remain intact.
- Fourteen staged files had trailing whitespace or extra EOF blanks. Only whitespace was normalized in checkout SQL/YAML/license copies; SQL tokens and license words are unchanged. Original extracted files and accepted portable artifacts were not edited. dbt checks were rerun afterward.

## Approved release workflow exception

The existing GHCR build/publish logic remains, using Dockerfile.rag, version/major.minor/latest tags and GHA build cache. Automatic tag pushes were removed. Dispatch must run from main, supply a 40-character SHA already in origin/main, a validated version and matching `RELEASE <sha> <version>` confirmation. Checkout uses that validated SHA with credentials not persisted. Actions are pinned to independently verified commit SHAs. No workflow was dispatched and no image was published.

Only the publish job has packages:write, after successful read-only validation, a fixed `foody-release` Environment, and `vars.FOODY_RELEASE_ENABLED == 'true'`. That enablement gate defaults disabled when unset. Input values enter shell through quoted environment variables; untrusted refs are not checked out with publishing credentials. Cloud keys are neither required nor supplied.

The owner must create/protect `foody-release`, require an independent reviewer, prevent self-review and administrative bypass where available, restrict deployment branches to main, protect main with PR review/required source CI checks, and only then set repository variable FOODY_RELEASE_ENABLED=true. Required-reviewer feature availability depends on repository/plan. **Account-side settings were not verified or configured; release authorization is BLOCKED until verified.** The manual review-only workflow remains execution-disabled.
