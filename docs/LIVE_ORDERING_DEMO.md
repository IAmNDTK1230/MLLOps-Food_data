# Live Ordering Demo

## Architecture and scope

The existing Foody stack now includes a customer Ordering Web at
`http://localhost:8502`. FastAPI writes transactional rows to the existing
PostgreSQL `fact_order` and `fact_review_v2` tables. Business Intelligence at
`http://localhost:8501` reads committed local facts. An optional Snowflake
mirror writes to RAW, and dbt builds STAGING and MART models. Review submission
uses the bundled PhoBERT ABSA checkpoint, then upserts one review by stable ID
into the accepted Chroma and BM25 indexes. Qwen remains the Sales SQL generator
for the existing monthly analytical scope and the RAG answer synthesizer.

Exactly three Sales restaurant IDs are enabled: 2642 (Chicken Plus - Tô Ký),
1803 (AZ Tea - Đặng Văn Ngữ), and 145 (Starbucks - Nguyễn Văn Trỗi). Their
canonical database names remain unchanged. The star is only a UI marker.

`config/live_demo_menu.json` was transcribed from the supplied `Menu quán.docx`.
`dim_menu_item` and `menu_item_variant` contain 46 items and 84 exact-price
variants. Six items without a deterministic price remain unavailable. The
server calculates totals from stored variant prices; browser cart prices are
display only. The seed is idempotent (`python -m src.ordering.seed`).

## Order and review rules

New orders carry `source='live_web'`. Historical orders and reviews remain in
the same canonical tables with `source='historical'`. Allowed transitions are
`PENDING -> PREPARING -> DELIVERING -> DELIVERED`; cancellation is allowed only
before delivery. Status history, item price snapshots, and timestamps are
stored. A delivered order may have one review; the restaurant ID comes from
the order, not the review form.

**Revenue and completed order count include only Delivered orders.** Pending,
Preparing, Delivering, and Cancelled orders have zero delivered revenue.
Historical `Delivered` title case and new `DELIVERED` upper case are both
recognized by the existing PostgreSQL daily/monthly views. Live demo daily
views filter `source='live_web'`, and the UI labels live vs historical totals.
Sales dashboard cache lifetime is five seconds; live demo views and scoped
Sales answers are queried without a cache.

PhoBERT predicts 12 aspect classes with `not_mentioned`, `positive`,
`negative`, or `neutral`. Only mentioned aspects are stored in
`fact_review_aspect`. The one shared overall rule yields POSITIVE only if all
mentioned aspects are positive, NEGATIVE only if all are negative, and NEUTRAL
otherwise. No mentioned aspect yields NEUTRAL and the reason
`No aspect confidently detected`. Displayed probabilities are **model scores**,
not calibrated confidence. Raw review text is preserved. The resumable
historical command is `python -m src.ordering.enrich_phobert`; it does inference
with the trained checkpoint and does not retrain or relabel ground truth.

Review indexing appends the new document to the active corpus and upserts its
stable ID into the existing Chroma and SQLite BM25 stores. The two index
manifests are updated after counts and source hash are computed. No full
historical rebuild is needed. A review already submitted cannot be submitted
again for the same order.

## Local and cloud behavior

`setup_demo.ps1` restores the original PostgreSQL dump on first setup, applies
additive migrations 006 and 007, seeds the menu, and starts Ordering Web with
Business Intelligence and monitoring. Running setup again skips restore and
does not duplicate menu items. Local PostgreSQL remains authoritative. Without
Snowflake credentials the order UI displays `Local DB: SAVED` and
`Snowflake: NOT_CONFIGURED`; this is expected for the portable local demo.
With configured credentials, `sync_entity` mirrors committed orders, line
items, reviews, and aspects into Snowflake RAW using stable keys. Run the
updated Snowflake bootstrap SQL to create and grant the live RAW tables before
enabling sync, then run dbt for STAGING and MART. Sync failures are reported
as FAILED and do not roll back local orders.

The existing Text-to-SQL AST allowlist, read-only execution, semantic checks,
and monthly Sales behavior stay in place. Explicit `live demo` / `hôm nay`
questions use a bounded, parameterized PostgreSQL view and are labeled
`DETERMINISTIC_FALLBACK`. This avoids mixing historical rows into today's
demo scope. Existing monthly Qwen Text-to-SQL sees delivered live orders
through the canonical Sales views; this direct daily fallback does not claim
a Qwen SQL generation.

## Thesis demo script

1. Open Business Intelligence and select **Live Demo** in Overview. Record
   Starbucks delivered count and revenue for today.
2. In Ask AI → Sales Text-to-SQL, choose Starbucks and ask: `Tổng doanh thu
   live demo hôm nay của Starbucks là bao nhiêu?` Record the scoped SQL facts.
3. Open Ordering Web. Choose ⭐ Starbucks and an exact-price Cold Brew variant.
4. Checkout. Show PENDING and the unchanged delivered count/revenue.
5. Use **Demo order control** to advance to PREPARING and DELIVERING. Confirm
   delivered revenue remains unchanged at each step.
6. Advance to DELIVERED. Return to Business Intelligence; count must increase
   by one and delivered revenue by the exact stored order total.
7. Ask the same scoped Sales question again. The answer must show the new value.
8. In Ordering Web, submit one review. Show PhoBERT's native aspect sentiments
   and the deterministic overall label.
9. Ask Review RAG about the new distinctive feedback for the same restaurant.
   Verify its review ID/citation and restaurant filter in the evidence.
10. Open System Monitor; show live order/review and PhoBERT counts, Snowflake
    sync state, and existing Prometheus/Grafana telemetry.

The local acceptance run observed one 65,000 VND Starbucks order: delivered
revenue stayed at zero through PENDING, PREPARING, and DELIVERING, then became
65,000 VND at DELIVERED. A cancellation raised cancelled count without raising
delivered revenue. A real review yielded FOOD#QUALITY positive and
SERVICE#GENERAL negative, so overall was NEUTRAL. Incremental RAG counts
rose from 15,454 to 15,455; an exact restaurant-filtered Cold Brew query
retrieved that review at rank 1. Cloud dbt tests were not run because this
local environment has no configured Snowflake connection.
