# Snowflake reconciliation gate

Status: NOT_RUN. No Snowflake account connection or load has been accepted in this work session. Do not enable primary Snowflake analytics from this document or a dbt target manifest.

| Critical check | PostgreSQL reference | Snowflake target | Result |
|---|---|---|---|
| Historical orders | fact_order source=historical: 400000 (previous local acceptance; recheck with tests) | MART.FACT_ORDER | NOT_RUN |
| Historical unique reviews | fact_review_v2 source=historical: 15456 | MART.FACT_REVIEW | NOT_RUN; verify ID hashing equivalence |
| Delivered revenue by restaurant/month/source | exact decimal sum(total_amount), UPPER(status)=DELIVERED | existing MART sales views + MART.MART_SALES_DAILY | NOT_RUN |
| Restaurant coverage and canonical names | union Sales and Review dimensions | MART.DIM_RESTAURANT | NOT_RUN; existing dbt currently Sales-derived |
| Historical enrichment and aspect counts | fact_review_aspect + fact_review_v2 model version | historical Snowflake enrichment not implemented | BLOCKED |
| Live order latest state/history | fact_order + order_status_history | RAW.LIVE_ORDER + proposed RAW.LIVE_EVENT | NOT_RUN |
| Live review/order uniqueness | unique order review and composite aspect key | RAW.LIVE_REVIEW / LIVE_REVIEW_ASPECT | NOT_RUN |
| dbt run/test and freshness | source batch hashes and lineage | run_results + sources artifacts from SAME DAG run | NOT_RUN |
| Snowflake dialect Qwen safety | current PostgreSQL acceptance suite | plan / AST / semantic / read-only / result verification | NOT_IMPLEMENTED |
| Accepted BI parity | same context/date/scope and three stars | Snowflake dashboard reader | NOT_IMPLEMENTED |

## Procedure
Use a consistent closed historical range and pause publication or record a common committed event boundary for live comparisons. Compare exact DECIMAL amounts (zero tolerance), distinct IDs, row counts, nulls, status/source breakdowns and all monthly groups, not grand totals alone. Investigate missing/extra IDs; never overwrite canonical IDs to force equality. Persist non-sensitive aggregates and source hashes only. No raw reviews/credentials in reports.

Require every critical check PASS on the actual account before switching analytical reads. Current explicit Snowflake selection raises a clear not-accepted error and records bounded telemetry; it never returns local data. PostgreSQL removal has a separate transactional gate.

Latency is NOT_MEASURED: record event_timestamp, RAW ingested_at, and successful Gold publication timestamp for the same event; calculate both phase durations and total. S3 published_at alone is not Snowflake/Gold availability. Target is near-real-time incremental analytics; no streaming claim.

## Current execution evidence
Read-only Snowflake login attempted after partial credentials were supplied: FAILED, HttpError 290404. S3 listing remains NOT_CONFIGURED (bucket absent). This is not historical ingestion, RAW, dbt, reconciliation or analytical acceptance. Local historical count recheck: 400000 orders / 15456 reviews; current aspect rows: 52760. Local regression and rollback-only outbox tests do not constitute a cloud PASS.

Source audit distinction: raw Review CSV has 15639 rows; canonical PostgreSQL review fact has 15456 historical rows. Require both RAW input-count equality and canonical deduplication equality, not an incorrect RAW=15456 gate. Source Sales extends through 2026-12-31, beyond the audit day: freeze the same Vietnam business date when comparing present-day marts and compare full historical/raw counts separately.
