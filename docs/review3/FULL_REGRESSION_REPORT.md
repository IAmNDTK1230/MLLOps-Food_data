# Full regression report

Git base db961723a24b0afc8af24ddae2a1fb02c8bf206e; current MAIN_ROOT additions uncommitted. WindowsPython3.12/.venv-ci; Linux existing CI image under strict network/model/private-asset guards.

|Run|Actual result|Duration|Evidence|
|---|---|---|---|
|Initial focused|108passed|6.70s|tool transcript|
|Expanded focused|115passed|6.79s|logs/review3/focused.xml|
|Windows strict broader|550passed/44skipped/16failed/10errors|44.54s|regression.xml|
|First Linux|637passed/49skipped/1failed|47.19s|regression-linux.xml|
|Final Linux|638passed/49skipped/0failed|41.92s|regression-linux-final.xml|

All XML under logs/review3. Windows failures contain sandbox network denial on internal asyncio socketpair used by Streamlit/ASGI; not PASS. Network guard not weakened; Linux networknone rerun resolves environment failure. One extraction test expected raw PENDING; accepted checkout already asserts exact Vietnamese success and hides raw enum. Restored accepted assertion, retainedGET-only/refresh checks. No business logic altered to satisfy tests.

Final command assembled existing genuine scripts/ci/run_tests.py TESTS for files present in extraction plus test_rag_v3.py/test_review3_features.py; pytest -q -p no:cacheprovider -p scripts.ci.safety_plugin --junitxml=/evidence/regression-linux-final.xml inside isolated readonly Linux container. Genuine-only test_integration_commit_guard.py absent in extraction, not counted.49skips include PG integration without isolated DB fixture; not live PG/cloud/model acceptance. Counts overlap, do not add.

Ruff PASS. Compile513Python/14YAML PASS. pipcheck PASS. dbtparse2projects PASS; canonical offlinecompile PASS after restoring accepted empty-catalog get_relation from checkout; dbtcontracts26models PASS. SixComposeconfigs/8Dockerfiles static PASS. Actionlint1.7.7 syntax PASS; shellcheck/pyflakes not installed. PS5.1 AST PASS. Existing API image smoke PASS after readonly mount of reviewed helper; missing-model503 correct.

No new model inference, deployment, paidcloud, UAT or load execution. Overall production integration remains PARTIAL. Earlier failed attempts retained, not hidden.

Final security check:40explicit source/doc/config candidates,962genuine tracked files and1176reachable history blobs scanned against credential patterns/configured private values,0findings. Coverage is fetched refs only, not unreachable/deleted/unfetched remote history. Genuine checkout status clean, no staging/commit/push. Deploy helper default dry-run PASS, no container changes; no real rollout/rollback acceptance.
