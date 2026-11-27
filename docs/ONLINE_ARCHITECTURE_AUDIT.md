# Online architecture audit

Audit date: 2026-11-20 (Asia/Ho_Chi_Minh). This is an extracted working tree, not a new release. Classifications distinguish runtime evidence from files on disk.

## Current flow
Ordering Web → API → PostgreSQL transactions → immediate SQL BI. Delivered reviews → actual PhoBERT ABSA → PostgreSQL enrichment → incremental BM25/Chroma updates → MiniLM/Qwen RAG. Qwen sales uses PostgreSQL plans, AST validation, semantic verification and read-only execution. An optional direct PostgreSQL → Snowflake mirror is separate from the desired S3 event pipeline.

| Component | Classification | Evidence and limits |
|---|---|---|
| PostgreSQL operational storage and local analytics | ACTIVE | Stable project postgres healthy; accepted historical counts 400000 orders / 15456 reviews. `src/ordering/service.py`, `src/warehouse/loader.py`, `src/ui/business_view.py`. |
| Ordering Web/API | ACTIVE | Existing checkout, state transitions, delivered-only revenue and review tests passed in preceding UI acceptance. No operational replacement exists. |
| BI | ACTIVE | Continuous Sales → Reviews → Ask AI page, 3647 restaurants, exactly three presentation-only stars. Direct PostgreSQL queries; no Snowflake adapter accepted. |
| Qwen Text-to-SQL | ACTIVE | Local safety chain in `src/sales/text_to_sql.py`; parser and transaction controls explicitly PostgreSQL. Snowflake dialect migration not accepted. |
| PhoBERT ABSA | ACTIVE | Actual 12-aspect model used in live review acceptance; mixed aspects produce NEUTRAL. |
| Chroma/BM25/MiniLM/RAG | ACTIVE | Existing packaged indexes and live upserts; preserve assets, no replacement or regeneration. Cloud hosting not accepted. |
| Prometheus/Grafana | ACTIVE | Running healthy stable containers; existing SQL, RAG, order, inference and optional cloud-sync counters. |
| Docker/startup | ACTIVE | `foody-full-demo`; shared .env.demo and compose arguments. PS5.1-compatible setup/start/stop; external existing volumes. |
| Airflow local service | ACTIVE | Service healthy; `foody_daily_batch` and `foody_cloud_raw` registered and paused. Registration is not successful DAG execution. |
| S3 historical upload | PARTIAL | `src/cloud_foundation.py` validates CSVs, hash-addressed keys and manifests. No configured bucket/credential chain found in shell/backend at initial audit. Actual object listing NOT_CONFIGURED. |
| Snowflake historical RAW | PARTIAL | Existing integration-backed external stage, CSV COPY, source audit and row gates. No credentials/SDK in local backend; connection/load NOT_CONFIGURED. |
| Snowflake live mirror | PARTIAL | `src/ordering/snowflake_sync.py` has stable-ID MERGE; direct network calls after local commit, no durable event outbox/replay, no status ordering guard. Not the target S3 pipeline. |
| dbt | CONFIGURED_BUT_NOT_ACCEPTED | Existing Snowflake RAW/STAGING/MART project with historical incremental facts and live marts/tests. `dbt/target` artifacts alone do not prove account execution. No adapter in backend. |
| Cloud DAG | CONFIGURED_BUT_NOT_ACCEPTED | Paused, unscheduled detect/validate/upload/COPY/dbt/test/gate/publish chain. Requires FOODY_CLOUD_DBT_ENABLED. Currently detects local source changes, not an S3-only source-of-truth watcher. |
| CI/CD | PARTIAL | README references .github workflows, but .github is absent in this extracted tree. Tests/scripts exist; no remote deployment accepted. |
| Databricks | NOT_USED in accepted Foody runtime | Legacy crawler/training CLI and tests still import its config/SDK. Obsolete for the online target, but not safe to delete wholesale without retiring those legacy commands. Remove active defaults from env example; retain historical code/docs. |
| Other legacy orchestration/infra assets | NOT_USED in target | Existing optional Prefect/Kafka/Terraform assets are not introduced or activated by this migration. |

## Gaps that prevent promotion
Historical source Review RAW has no canonical review_id; dbt derives SHA2 from Snowflake JSON formatting while PostgreSQL derives IDs in Python. Equality is unproven and must be reconciled, not assumed. Historical PhoBERT enrichment/aspects are not in CSV RAW. Existing aspect/sentiment marts contain live reviews only. Historical sales summary marts and live marts are separate. Existing live RAW lacks menu, restaurant snapshot and status-event history. A Sales-only row-count PASS is insufficient to switch the accepted BI or Qwen.

## Evidence policy and migration order
Create field mapping first; read-only S3 inventory and Snowflake connection checks next. Do not invoke bootstrap (creates billable resources), uploads, COPY or dbt automatically before configuration and prerequisite checks. Preserve raw objects. All online execution results remain NOT_CONFIGURED/NOT_RUN until actually run. An explicit Snowflake mode must fail closed rather than reuse PostgreSQL. PostgreSQL remains required for transactions and local analytical paths.

## Transition and target
Transition: PostgreSQL operational store + durable transactional events → immutable S3 event/archive objects → canonical Snowflake RAW → existing dbt Silver/Gold → accepted analytics readers. Target online: separately hosted Ordering/API, managed operational store, S3, Snowflake, Airflow, independently hosted Qwen/PhoBERT/RAG and monitoring. No Kafka/Databricks requirement. No PostgreSQL removal until operational replacement and separate end-to-end acceptance pass.

## Implementation and verification addendum
Explicit FOODY_MODE / ANALYTICS_BACKEND validation now protects BI and sales/cross/Qwen entrypoints; selecting Snowflake raises a not-accepted error and records bounded telemetry. No Snowflake analytical adapter is claimed complete. BI layout remains unchanged; only the Ordering public URL is now configurable.

`008_online_event_outbox.sql` provides atomic order-history/item and deferred review/aspect snapshots. Rollback-only PostgreSQL tests passed; migration is NOT applied to the active operational database in this phase. `event_export` uses conditional S3 PUT and immutable-body conflict detection; S3 failures remain pending. The CLI and paused opt-in S3-only Airflow DAG are preparation, not a proven end-to-end cloud pipeline. Existing historical cloud DAG/dbt models are preserved.

Secret configuration: cloud entries mistakenly added to .env.demo were separated into private .env.local, unparsed private lines retained as comments, AWS_ACCESS_KEY_SECRET corrected to AWS_SECRET_ACCESS_KEY, Compose validated afterward. No secret values recorded in this audit. The read-only login attempt returned HttpError 290404; missing named settings: FOODY_S3_BUCKET, SNOWFLAKE_WAREHOUSE, SNOWFLAKE_DATABASE.

Regression evidence: focused selection produced 385 passes, 2 skips and 2 missing-file-fixture failures. After providing the unchanged Compose/Dockerfile/monitoring files to the existing test container, both failed checks passed. Separate rollback-enabled ordering/outbox selection: 13 passed. Required subset includes real cached PhoBERT inference, RAG contracts, Qwen plan/AST/semantic tests, security and observability tests. Full-tree pytest was attempted but interrupted by loss of the Docker exec session; all eight demo containers exited 255 (OOMKilled=false), then were restarted unchanged. Full suite is INCOMPLETE, not PASS. No causality for Docker interruption is asserted.

Preservation checks: historical 400000 orders / 15456 reviews / 52760 current aspect rows; local BI smoke passes with 3647 options, exactly three stars and zero tabs; explicit Snowflake mode smoke displays a no-fallback error. No models or indexes regenerated. Cloud RAW/dbt/reconciliation/SQL/dashboard/latency acceptance is pending.

Actual local historical source inspection executed successfully: order_cleaning.csv = 400000 rows, SHA256 6ba29ff7641b75a623a1e5e8a83b65d3578ba2eda01c443bf9eb8e3f451435cf; data_2025_2026.csv = 15639 raw rows, SHA256 4a5e4cc1d7b1f9eb9b2d392e551545e6c3b9082bbc8dfe01ddf17002aea8e787; accepted joint batch 896d0b521a4ee20edd60. RAW reviews must preserve 15639 input rows while canonical reconciliation expects 15456 deduplicated reviews. Sales source dates extend through 2026-12-31; align future-date exclusion and business-date cutoffs when comparing marts. This proves local source audit only, not S3 contents or cloud ingestion.

Optional boto3/Snowflake SDKs were installed only into the existing backend execution environment for the readiness attempt; no separate environment or image was created. New-module Ruff checks and formatting passed. All seven HTTP service health endpoints returned 200 after recovery; PostgreSQL is healthy. The outbox publisher CLI reports DISABLED / published=0; active operational outbox table remains absent because migration tests rolled back. Airflow import-error inspection returned an empty list.
