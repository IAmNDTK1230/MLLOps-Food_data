# CI/CD deployment evidence

|Check|Result|Evidence|
|---|---|---|
|Hosted baseline CI|PASS|[5jobs](https://github.com/IAmNDTK1230/MLLOps-Food_data/actions/runs/46139451515),db961723|
|New workflow syntax|PASS|actionlint1.7.7/config explicit|
|Helper PS5.1 syntax|PASS|PowerShell AST parser|
|Deploy/rollback source|PARTIAL|scripts/review3/Deploy-Foody.ps1,not executed|
|Live automatic CD|BLOCKED|No approved configured always-on target demonstrated|
|Live rollback|BLOCKED|No rollout performed|

Helper default dry-run. -Execute gated only after owner review: capture old images/mounts/GIT_SHA for rag-backend,ordering-web,streamlit; retain rollback tags; pull immutable digest; Compose config; up --no-deps --no-build --pull never only these3; wait API/bothUI HTTP200; compare mounts; on failure request rollback to captured images/versions. Owner verifies rollback health. No atomic rollout guarantee, migrations, seed, down/prune or data-volume recreation.

Do not execute against accepted demo merely to create evidence. Owner provision separate approved target, exact artifacts/private settings, access ACL and deployment window first. Suggested dry-run only:
powershell -NoProfile -File scripts/review3/Deploy-Foody.ps1 -ProjectRoot <approved-root> -ImageRef ghcr.io/<repo>/app@sha256:<64hex> -CommitSha <40hex>
Placeholders are not runnable evidence. Do not add -Execute before target review. Existing manual release remains unchanged.
