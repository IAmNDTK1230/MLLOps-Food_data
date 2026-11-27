# Schema mapping (before Snowflake changes)

Existing namespaces: Snowflake RAW / STAGING / MART. Extend these rather than creating a second warehouse. PK/FK are logical analytical contracts and require dbt tests; do not assume Snowflake standard-table constraints enforce uniqueness.

| Entity / source field | Canonical Snowflake destination.column | Type / key / relationship | Transformation / acceptance |
|---|---|---|---|
| Restaurant dim_sales_restaurant.restaurant_id | MART.DIM_RESTAURANT.RESTAURANT_ID | VARCHAR PK; parent of order/review/menu | Preserve string ID; union Sales/Review namespaces before promotion. |
| restaurant_name | MART.DIM_RESTAURANT.RESTAURANT_NAME | VARCHAR | Preserve canonical text; stars never persisted. Existing dbt majority-name rule requires reconciliation. |
| is_live_demo | MART.DIM_RESTAURANT.IS_LIVE_DEMO (extension pending) | BOOLEAN | Only 2642, 1803, 145; presentation marker derives from ID. |
| Historical CSV order_id/order_date/sales_amount/order_status | RAW.SALES_SOURCE → STAGING.STG_SALES → MART.FACT_ORDER | VARCHAR PK; DATE; NUMBER(14,2); VARCHAR | Existing RAW text casts. Historical title-case statuses preserved in existing marts; normalize only at unified read boundary. |
| Live fact_order.order_id/restaurant_id | RAW.LIVE_ORDER.ORDER_ID / RESTAURANT_ID | VARCHAR PK / FK restaurant | MERGE by order_id, never overwrite newer status with older events. |
| total_amount/order_status/source | RAW.LIVE_ORDER.TOTAL_AMOUNT / ORDER_STATUS / SOURCE | NUMBER(14,2), VARCHAR | Revenue only DELIVERED; CANCELLED excluded. No terminal-state reversal. |
| created_at/updated_at/delivered_at/cancelled_at | RAW.LIVE_ORDER same fields | TIMESTAMP_TZ | Retain UTC instants; Asia/Ho_Chi_Minh business date. Compare event sequence for ordering, not just equal timestamps. |
| fact_order_item.order_item_id/order_id/menu_item_id/variant_id | RAW.LIVE_ORDER_ITEM same fields | VARCHAR PK; FKs order/menu/variant | Existing stable item ID; immutable line snapshot. |
| quantity/unit_price/subtotal | RAW.LIVE_ORDER_ITEM same fields | NUMBER / NUMBER(14,2) | subtotal=quantity*unit_price; server-side price authoritative. Item/variant name snapshots not mirrored yet. |
| Historical review_time/rating/comment/restaurant_id | RAW.REVIEWS_SOURCE → STAGING.STG_REVIEWS → MART.FACT_REVIEW | DATE / NUMBER(4,2) / VARCHAR / VARCHAR FK | CSV exact duplicates retained RAW, canonical dedupe in staging. Python vs SQL review-ID equivalence MUST be proven. |
| fact_review_v2.review_id/order_id/restaurant_id | RAW.LIVE_REVIEW same fields | VARCHAR PK; unique order FK | One review per DELIVERED order. Preserve existing review_id; do not rehash live IDs. |
| review_text/rating/overall_sentiment/created_at | RAW.LIVE_REVIEW same fields | VARCHAR / NUMBER / VARCHAR / TIMESTAMP_TZ | Review text preserved. Rating scale and model version must be carried through unified marts, not silently mixed. |
| historical overall_sentiment/absa_model_version | RAW historical enrichment extension PENDING | VARCHAR | Not present in source CSV; must ingest existing enriched artifact by canonical ID without retraining. |
| fact_review_aspect.review_id/aspect/model_version | RAW.LIVE_REVIEW_ASPECT same fields | composite PK; review FK | Existing native 12-aspect identifiers; historical aspect ingestion still pending. |
| sentiment/score | RAW.LIVE_REVIEW_ASPECT same fields | VARCHAR / FLOAT | positive,neutral,negative; score uncalibrated; no fabricated predictions. |
| dim_menu_item/menu_item_variant | RAW menu/variant representation PENDING | stable PKs/FKs, NUMBER(14,2) prices | Operational menu remains PostgreSQL; no duplicate Snowflake tables created until accepted snapshot design. |
| order_status_history.status_event_id/order_id/previous_status/new_status/changed_at | RAW.LIVE_EVENT payload / event_id (new event archive) | VARCHAR event PK, order FK, TIMESTAMP_TZ | Durable outbox event ID; ORDER_CREATED, STATUS_CHANGED, ORDER_CANCELLED, ORDER_DELIVERED, REVIEW_SUBMITTED. Preserve append-only history. |
| outbox event_id/payload/event_timestamp | S3 events/v1 → RAW.LIVE_EVENT | VARCHAR / VARIANT / TIMESTAMP_TZ | Immutable versioned envelope; publish acknowledgement only after S3 success. Event RAW is audit/history, not another canonical order table. |
| source file/hash/batch/loaded_at | existing RAW tables SOURCE_FILE/SOURCE_HASH/BATCH_ID/LOADED_AT | lineage | No source delete; explicit manifest identity and reconciliation gates. |

Promotion requires historical counts, restaurant coverage, exact money totals by month and source, review IDs, all historical aspects, one-review-per-order, event ordering/replay and no duplicate vector IDs. See SNOWFLAKE_RECONCILIATION.md. No application source switches based on file existence.
