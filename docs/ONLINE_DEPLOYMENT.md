# Online deployment preparation

## Current release boundary
This checkout remains the primary project. No cloud infrastructure has been created, no paid resources purchased, no new Docker project or release produced. Existing accepted local UI and PostgreSQL remain active. Target: Ordering → operational store → durable events → immutable S3 → Snowflake RAW → dbt STAGING/MART → BI/Qwen, with independent PhoBERT/RAG/Qwen hosting and Prometheus/Grafana. Use “near-real-time incremental analytics”, not streaming.

## Configuration and safe readiness
Keep FOODY_MODE=local and ANALYTICS_BACKEND=postgres until the reconciliation and SQL/dashboard gates pass. `.env.local` is gitignored and already excluded by `.dockerignore`. Never COPY it into an image, put secret values in scripts, command arguments, screenshots, docs or reports. AWS SDK uses environment/profile/IAM role; the existing cloud loader uses integration-backed S3 stages rather than embedding AWS keys in Snowflake SQL.

Use Python 3.11+ in the existing deployment environment with requirements-cloud.txt for AWS/Snowflake and requirements-dbt.txt for transformations. The accepted backend initially lacks these optional SDKs. No cloud acceptance follows from installing them.

From this project, read-only readiness:

```powershell
.\scripts\online_preflight.ps1
```

This sends private `.env.local` configuration over stdin to the existing backend probe, never to a container file. Install optional cloud SDKs in that execution environment first. Host AWS profiles/private key paths must be accessible to the process executing the SDK; the stdin wrapper supports environment credentials, not automatic host profile/key-file mounting. On a Python 3.11+ host with its profile/key files available, use `python -m scripts.online_preflight --env-file .env.local` instead. Cloud permissions must be supplied by the operator. Initial result: S3 NOT_CONFIGURED; Snowflake NOT_CONFIGURED. After the operator supplied partial private configuration, Snowflake login was actually attempted and failed with sanitized HttpError number 290404; S3 bucket and Snowflake warehouse/database remain missing. No cloud load was attempted. LIST/SELECT PASS would prove access only, not ingestion or reconciliation.

## Exact next rollout steps
1. Configure AWS_REGION, FOODY_S3_BUCKET, FOODY_S3_PREFIX and AWS SDK authentication; SNOWFLAKE_ACCOUNT/USER/WAREHOUSE/DATABASE and password or private key, plus permitted ingest/transform/read-only roles. Use .env.example names; never paste secrets into source.
2. Run read-only preflight. Inspect actual S3 object keys; do not assume `source/order_cleaning.csv` or `source/data_2025_2026.csv` exists. Existing uploader instead uses hash-addressed `foody/raw/...` objects. Resolve mapping/permissions before any upload.
3. Run `python -m scripts.cloud_foundation inspect` to validate local accepted CSV hashes and counts. Review generated `bootstrap-sql`; do NOT invoke `bootstrap` automatically: it creates warehouse/database/roles and requires separate operator authorization. Reuse existing integration/stage/tables where configured.
4. With existing infrastructure confirmed, run the existing cloud ingestion CLI in its configured environment. `upload` writes immutable source/manifests; `run` additionally COPY/loads RAW with accepted source-count gates. No source deletion. Serialize loads; current RAW batch race checks alone are not an enforced concurrent uniqueness constraint.
5. In the existing cloud Airflow environment, FOODY_CLOUD_DBT_ENABLED=true enables the paused `foody_cloud_raw` chain. Set role/profile secrets through Airflow Connections/environment securely. Run dbt → test/freshness → quality → publish, inspect artifacts from that same invocation. Do not reuse a stale dbt_ready.json as acceptance.
6. Complete gaps from schema_mapping.md: exact canonical review IDs, historical PhoBERT/aspects, restaurant union, menu/status history and unified source coverage. Run reconciliation; keep analytics mode local until every critical metric matches.
7. Implement and accept a dedicated Snowflake BI adapter and Snowflake dialect Qwen plan/AST/security/semantic/read-only/result verification. Existing PostgreSQL executor is deliberately blocked when Snowflake is selected; no unsafe SQL string rewriting/transpilation shortcut is introduced.
8. For new live events, apply `008_online_event_outbox.sql` through the existing migration runner AFTER rollback acceptance. Triggers capture history/items and deferred complete review/aspect snapshots in the original transaction. Existing events are not silently backfilled; plan a bounded history backfill with deterministic identity and reconciliation before cloud promotion.
9. Enable FOODY_LIVE_EVENT_SYNC_ENABLED only in the publisher environment and use `export_pending` in a caller-owned transaction. The additive `foody_live_event_export` DAG is paused and unscheduled by default; it publishes only S3 events. With the flag set, it uses FOODY_LIVE_SYNC_INTERVAL_SECONDS (minimum 30 seconds), one active run, bounded batches and two retries. The equivalent CLI is `python -m scripts.export_live_events --env-file .env.local --limit 100`. Immutable PUT is conditional, failures stay pending, and crash-after-upload replay compares the same body. S3 publication is not Snowflake ingestion or Gold readiness. RAW event loader/state projection and cloud scheduling acceptance remain pending; do not advertise an end-to-end pipeline yet.
10. Record created/event time, RAW ingestion time and Gold publication time for each test order. Demonstrate delivered revenue increases by 65000 within the configured interval, while pending/preparing/delivering/cancelled do not contribute. Publish measured latency only after actual cloud execution.

## Service URL separation
Ordering client: FOODY_ORDERING_API_URL (existing requests client). BI ordering action: FOODY_ORDERING_PUBLIC_URL (configurable; local default retained). Qwen: QWEN_BASE_URL. PostgreSQL: FOODY_DATABASE_URL and separate FOODY_AI_DATABASE_URL. Airflow: existing cloud overlay/private env (FOODY_CLOUD_ENV_FILE, default .env.local). Snowflake and S3: existing SDK environment/profile/role chain. Set public HTTPS URLs and managed operational DSNs explicitly for an online deployment; do not expose database credentials to frontend code. Chroma/BM25/model artifacts must live on an independently hosted persistent service/volume; this work does not duplicate or move them.

## Acceptance and rollback
See ONLINE_ARCHITECTURE_AUDIT.md, schema_mapping.md, SNOWFLAKE_RECONCILIATION.md and POSTGRES_DEPRECATION_PLAN.md. Keep the healthy stable project and its volumes. No PostgreSQL removal, vector replacement, new LLM, Kafka, Terraform, Kubernetes, Spark or Databricks is part of this path.
