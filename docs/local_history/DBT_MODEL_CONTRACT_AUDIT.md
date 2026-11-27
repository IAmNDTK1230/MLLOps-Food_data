# Foody Intelligence — dbt model contract audit

Date: 2026-11-25. No Snowflake connection, migration, dbt build, data reload or production write was executed.

## Two distinct projects

The scheduled `dags/foody_cloud_incremental.py` invokes **dbt_foody/foody_analytics** through the restricted-role wrapper. This is the canonical incremental project: RAW.ORDERS and RAW.REVIEWS, six models and 13 declared data tests. The historical 19/19 cloud build belongs to that project; it is not a new result from this task.

The separate **dbt/** project is the older CSV foundation: RAW.SALES_SOURCE / REVIEWS_SOURCE plus legacy LIVE_* sources, 20 models and 109 declared data tests after the new legacy model contract checks. Its copied mart_cross_analysis referred to a nonexistent stg_orders and enrichment fields absent from its CSV stg_reviews. CI previously validated only this legacy project.

## Corrected DAG

```mermaid
flowchart TD
  CO[Canonical RAW.ORDERS] --> SO[Canonical stg_orders]
  CR[Canonical RAW.REVIEWS with persisted enrichment] --> SR[Canonical stg_reviews]
  SO --> CM[Canonical mart_cross_analysis]
  SR --> CM
  SO --> DS[Daily/monthly Sales and restaurant marts]
  CSV1[CSV RAW.SALES_SOURCE] --> LS[Legacy stg_sales / fact_order]
  LS --> LM[Legacy restaurant_monthly_sales]
  CSV2[CSV RAW.REVIEWS_SOURCE] --> LR[Legacy stg_reviews / fact_review]
  LR --> RM[Legacy restaurant_monthly_reviews]
  LM --> LC[Legacy mart_cross_analysis: csv_foundation]
  RM --> LC
  DIM[Legacy dim_restaurant] --> LC
```

## Canonical contract — retained

- Order IDs and canonical/source linkage pass through stg_orders; restaurant IDs and names remain source-owned.
- Dates derive from date_key via TRY_TO_DATE YYYYMMDD. Review timestamps and provenance remain available separately. This task did not change the accepted time-key semantics.
- delivered_revenue sums COALESCE(total_amount,sales_amount) only when UPPER(order_status)=DELIVERED; delivered_orders uses the same status test.
- total_sales and avg_order_value in the accepted canonical cross model remain all-status sales_amount measures. They are distinct from Delivered revenue/AOV and must not be relabeled interchangeably.
- stg_reviews preserves persisted relevance_label/score, ABSA version/predictions and provenance. Sentiment is normalized from overall_sentiment or predicted_sentiment. Eligibility requires ABSA version, a recognized POSITIVE/NEUTRAL/NEGATIVE label and exclusion of NOT_RELEVANT.
- Positive/negative rates divide by eligible_reviews, not all reviews. Relevant review count uses explicit RELEVANT labels. live_web ratings are scaled from 0–5 to 0–10 in avg_rating_10; historical values are retained.
- No labels, predictions or relevance scores were inferred or fabricated here. The canonical SQL was not rewritten to change these definitions.
- Canonical sources.yml now reads database/schema environment variables, retaining FOODY/RAW defaults. CI supplies FOODY_CI_PARSE_ONLY; hardcoded production source binding is removed.

RAW column provenance is checked against sql/snowflake/bootstrap.sql for the CSV project and config/portable/cloud_owner_template.sql plus the existing incremental MERGE projections for the canonical project. These are checked-in contracts, not a fresh inspection of the production warehouse. Existing source documentation has mixed dates; historical acceptance reports do not prove current physical parity.

## Legacy cross-model repair

The invalid draft was replaced with an explicit **csv_foundation** monthly alignment of already-supported monthly Sales and Review models, joined by restaurant ID and period, with the existing restaurant dimension for labels. Delivered-only revenue, Delivered AOV, order status counts/rates, Review count and mean rating retain their upstream definitions.

Gross sales is explicitly separate from Delivered sales. Missing Sales/Review periods retain NULLs and have has_sales_period / has_review_period flags; they are not silently reported as observed zeros. Sentiment/relevance metrics are absent from this legacy output contract because the RAW CSV projection has no such enrichment. They were not null-filled or manufactured to pass compilation. Those metrics remain in the separate canonical project. The old draft's unsupported columns and aliases are not a compatibility promise; its graph was invalid and no deployment of this correction occurred.

## Actual validation

- PASS: dbt parse for both projects, using dummy credentials, isolated log/target paths and process-wide denied network.
- PASS: actual dbt compile for the canonical project with --no-populate-cache --no-introspect and denied network. Six models and 13 test SQL definitions were compiled; no data tests were executed in a warehouse.
- PASS: offline Jinja/SQLGlot validation of all 26 models against declared RAW columns, dependencies and output projections.
- PASS: four synthetic SQL tests covering both project contracts, outer-join coverage, Delivered revenue, rating normalization and eligible sentiment denominators.
- BLOCKED/SKIPPED: legacy incremental dbt compile attempted offline but requires adapter relation/connection state; it failed with “connection never acquired”. No production credentials were supplied to bypass it. Its graph and projections passed the separate offline checks.
- NOT RUN: cloud dbt build/test, freshness, source/target row-count reconciliation, current physical warehouse schema and runtime grants.

The canonical model groups by restaurant name but joins monthly groups on ID/month. Name consistency and group uniqueness remain a data-quality assumption to verify in an explicitly authorized warehouse acceptance window. No live parity claim is made from these synthetic tests.

Evidence: logs/ci_dbt/*/parse.log, canonical compile.log, contracts.json, logs/final_ci/dbt_synthetic_tests.log and the final JUnit report. Historical target directories were not used as new acceptance evidence; output paths for this task are under ignored logs/ci_dbt.
