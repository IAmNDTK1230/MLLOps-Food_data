# Final operational acceptance — 2026-11-29

Decision: SOURCE IMPROVED / LIVE RECOVERY BLOCKED / NO DEPLOYMENT.

## Executed status

| Area | Status | Evidence / limitation |
|---|---|---|
| Original evaluation preservation |PASS|Frozen data/addendum/results/manifest/summary hashes unchanged; original module hash unchanged.|
| Actual Qwen debugging |EXECUTED, PARTIAL|8-case development round2/6 dynamic supported;3-case follow-up1/1 supported but1/3 overall. Unsupported/ambiguous0/2 in both. No new unbiased test score.|
| SQL source safety |PASS focused tests|Context budget/truncation, shared correction cap, exact date/entity/projection/grain and no gold SQL.|
| Cancellation / outbox fixtures |PASS|Ownership, valid/invalid states, repeated requests, conditional update/race and single cancellation event.|
| Regression |403 PASS,2 SKIPPED|Separate final-system suite59 PASS. Counts are per executed suite.|
| Ruff |PASS|app/src/tests/scripts/review3, no findings.|
| Python compile |PASS|262 application/source/review3-script files.|
| dbt |PASS OFFLINE|Parse and compile both projects, network denied, temporary outputs; no live dbt execution.|
| Prometheus |PASS read only|foody-api/foody-streamlit UP, no scrape errors; candidate50 expressions query successfully.|
| New monitoring gauges |NOT DEPLOYED|Live pending5 exists; oldest-age and DAG-paused series absent in old image. No fake zero.|
| Grafana provisioning |NOT TESTED / not authorized|Candidate outside live bind mount retained; no dashboard provision/API mutation.|
| Snowflake recovery |BLOCKED|Missing new RAW/STAGING/audit/order keys; scoped cloud mutation requires owner approval.|
| Production cancellation/new UI |NOT TESTED|No accepted image/service recreation or schema migration.|
| CI/CD and genuine checkout |PRESERVED|feature/foody-cicd-integration clean at db961723a24b0afc8af24ddae2a1fb02c8bf206e; no workflows/commit/push.|

Skipped2 tests require explicit canonical FOODY_TEST_DATABASE_URL; it was deliberately not supplied. The existing cross-general matrix suite is separately BLOCKED by missing data/evaluation/cross_intelligence_cases.json; no substitute dataset/silent skip. Current comprehensive selection excluded that uncollectable file. A new independent holdout is NOT AVAILABLE / NOT RUN.

Initial broader test attempt found one429 vs403 because earlier tests consumed the shared limiter. Fixed ONLY the cancellation test fixture's limiter isolation, not production throttle. Final extra suite initially rejected keyword DSN at its obsolete hardcoded port55439. Corrected guard to parse DSN and allow ONLY known isolated loopback ports18543/55439 + fixed test database name. Rerun59 PASS. Initial failures are retained here rather than relabelled success. Scikit-learn artifact-version and Starlette deprecation warnings remain; accepted model artifacts unchanged.

## Exact source/test files added or modified in this continuation

- src/sales/dynamic_sql_v2.py (new)
- src/sales/general_service.py
- src/monitoring/cloud_pipeline.py
- src/monitoring/system_status.py
- scripts/review3/audit_qwen_strict.py (new)
- scripts/review3/evaluate_dynamic_v2.py (new)
- tests/test_dynamic_sql_v2.py (new)
- tests/test_customer_cancel_health.py (test isolation only)
- tests/test_final_system_regression.py (isolated-DSN guard only)

Documents: docs/review3/QWEN_0_60_ROOT_CAUSE.md, QWEN_DYNAMIC_SQL_IMPROVEMENT.md, QWEN_DYNAMIC_SQL_REEVALUATION.md, OUTBOX_SNOWFLAKE_RECOVERY.md (append prior findings), ORDERING_SYNC_ACCEPTANCE.md, FINAL_OPERATIONAL_ACCEPTANCE.md.

New experiment artifacts only: reports/analytics_generalization/strict_diagnostic/{failure_cases.csv,summary.json}; v2_development/{pilot_1.json,manifest.json,results.jsonl,summary.json,source_dynamic_sql_v2.py,source_evaluate_dynamic_v2.py}; v2_followup/{manifest.json,results.jsonl,summary.json,source_dynamic_sql_v2.py,source_evaluate_dynamic_v2.py}. Both small source-snapshot pairs match their sealed manifests. These contain synthetic fixture evidence, no private environment or credentials. No model/project copy or ZIP.

## Safe next steps

Keep general SQL opt-in disabled until unsupported/ambiguous behavior and a NEW untouched evaluation pass. Preserve current models; consider separate model comparison/fine-tuning only with a new task. Do not present this small development subset as generalization improvement.

Owner must separately authorize old-run resolution, exact4-event finite recovery and any source deployment. Follow OUTBOX_SNOWFLAKE_RECOVERY.md prerequisites/abort checks; review81 remains excluded. Do not unpause blindly: old scheduled/up_for_retry tasks may resume. Do not apply optional reason migration/deploy/provision as part of a read-only audit. Runtime remains honestly DEGRADED with backlog, not cosmetically green.

Final cleanup/verification: disposable tmpfs PostgreSQL fixture stopped after checking exact container/DB name and absence of named volumes. All8 accepted Foody containers remain running. Final read-only metadata: DAG PAUSED, fresh scheduler heartbeat, zero active task instances for the old run, POTENTIALLY_STALE classification. Ruff and262-file compile passed again; all protected original artifact hashes still match. No private environment, accepted image, production record or Git index changed.
