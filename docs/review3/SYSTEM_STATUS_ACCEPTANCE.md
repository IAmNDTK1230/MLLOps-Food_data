# System status acceptance

SOURCE FIXED; LIVE DEPLOYMENT NOT AUTHORIZED / NOT TESTED.

/backend /system-status returns HEALTHY/DEGRADED/DOWN, a safe primary reason, pending count/oldest timestamp, last verified gate, Airflow state/heartbeat and RAW-load observation. It contains no credentials, customer bodies, DSNs, S3 keys or operator-only raw SQL diagnostics. Internal order sync diagnostics remain operator-authorized.

Core DOWN is reserved for observed backend/PostgreSQL/Ordering failures. Missing core/queue/scheduler/DAG/cloud completeness or RAW-load evidence cannot certify HEALTHY. Cloud-disabled mode is explicit. HTTP Airflow failure degrades status even if a scheduler heartbeat is fresh. The UI no longer labels scrape-target equality as overall System Health. Backend unavailability is UNKNOWN, not fabricated success.

Metrics: foody_online_event_pending_age_seconds; foody_outbox_observed; foody_airflow_dag_paused; foody_airflow_scheduler_heartbeat_age_seconds; foody_cloud_quality_gate_age_seconds; foody_cloud_last_batch_items; foody_cloud_raw_loaded_timestamp_seconds; foody_cloud_stage_observed_timestamp_seconds. Bounded labels only. Last-batch counts are gauges, not cumulative counts; absent observations use NaN. Offline ledger missing duration/rows/gate no longer become fake zero/PASS. Existing counters remain real observations.

Initial isolated suite: 35 PASS, 2 FAIL (UI three-second timeout and shared-fixture first-100-event assumption). Subsequent run: 36 PASS, 1 FAIL (new cancellation fixtures left progressing orders for an existing progression test). Corrected test isolation, scoped the batch assertion to its own sequence, allowed UI initialization 20 seconds without weakening assertions. Fresh disposable fixture rerun: 37 PASS. Fixture writes were only to host 127.0.0.1:18543 / foody_ordering_fix_test; no named volume. Starlette deprecation and scikit-learn artifact-version warnings remain. Additional final checks are appended below.

No accepted containers, cloud data, private env, genuine checkout, CI workflows, model/index artifacts were changed. A broad Windows regression attempt stalled and was interrupted; do not present it as PASS. Earlier Linux regression counts are historical, not new acceptance for these edits.

## Final executed checks

- Focused source/API/Streamlit/health/gateway suite: 34 PASS before the scheduler-only test was added.
- Final relevant Sales/analytics/Cross/gateway/monitoring/cancellation regression: 352 PASS, 2 SKIPPED (9.01 seconds), model-free, isolated database only.
- Isolated ordering/feedback/outbox suite: 37 PASS. Counts overlap; do not sum as unique test cases.
- Ruff across app/src/tests/scripts/review3: PASS, zero findings.
- Python compilation: PASS, 259 application/source/review3-script files.
- Actual Compose config with all four accepted files plus private env references, output suppressed: PASS. No service operation.
- Prometheus candidate query syntax: 50/50 success; both real targets UP. Actual /metrics confirms empty labelled families and histogram count=0. New candidate gauges NOT deployed.
- Optional migration013 applied/idempotently verified ONLY in disposable fixture; accepted schema untouched.
- Broad Windows AppTest initially blocked in socketpair initialization under sandbox (faulthandler stack captured); authorized local-network execution resolved it. No product code workaround was introduced for the sandbox.
- One old Sales smoke assertion expected superseded text `Verified Analysis`; fixture lacked final execution provenance. Updated it to assert actual `Sales Analysis` / `Deterministic fallback` while preserving comparison/trend output checks. No application Sales display was changed for this test.
- BLOCKED separately: tests/test_cross_general_evaluation.py cannot collect because data/evaluation/cross_intelligence_cases.json is missing in MAIN_ROOT and not tracked in the genuine checkout. No evaluation dataset was fabricated, no silent skip added. The 352 PASS excludes this uncollectable file.
- Deployed UI, customer cancellation on real data, real S3/Snowflake recovery, dbt mart acceptance and new Grafana provisioning: NOT TESTED / NOT AUTHORIZED. Genuine checkout remains clean at db961723a24b0afc8af24ddae2a1fb02c8bf206e. CI/CD remains paused.
