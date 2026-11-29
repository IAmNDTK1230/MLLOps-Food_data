# Ordering synchronization acceptance — source PASS, live recovery BLOCKED

## Live evidence (read only)

- PostgreSQL: order exists DELIVERED,40000 VND; four valid unique committed event UUIDs at sequences77–80, attempts0. Pending total5 includes unrelated review81.
- Publisher: invoked by the paused Airflow DAG, no independent always-on consumer. No current outbox writer locks, no local task/dbt worker identified; scheduler heartbeat fresh.
- Old run09:08 remains RUNNING with unfinished/retry tasks. No task states changed. Current pause cause unproven.
- S3: all4 exact keys return404. RAW/STAGING same new order absent. Audit same event IDs absent. No actual sync acceptance.
- Existing warehouse/mart group1803/Nov29:1 delivered order/84592 VND. Local canonical group:2/124592. Existing group row is historical and must not be overwritten as evidence of new ingestion.

## Source/fixture verification

Existing publisher uses scoped event_ids, transaction locking and stable immutable keys/content checks; attempts/retry errors persist on failure. Loader restricts IDs, validates canonical source/identity, rejects unsafe collisions and protects against older event sequences. Existing dbt dependency/unique-key/incremental group contracts verified. No new direct writer, infrastructure or hot-mounted DAG change.

New confirmed health fix: require all FOUR cloud-stage callbacks to share a nonempty run ID before declaring a fresh complete gate; an old export must not certify new load/build/gate. New read-only metadata diagnostic reports long unfinished runs with zero active task instances as POTENTIALLY_STALE and never marks failed automatically. Metadata observation is not an external-job guarantee.

403 model-free regression cases passed,2 skipped; an additional59 final-system cases passed on disposable PostgreSQL. This includes retries, replay/hash identity, scoped Sales vs reviews, failed dbt without receipts, order/status/cancellation event kinds, delivered-only revenue and cancellation authorization/concurrency. dbt parse+offline compile passed for both projects with network denied, output temporary; DDL/dependency contracts passed. No accepted schema/migration/seed, live data or volume was touched.

Customer cancellation remains SOURCE FIXED only, PENDING/PREPARING and per-order capability; optional reason migration013 only applied to fixture. UI uses canonical status/confirmation; live cancellation NOT TESTED. No deployment allowed.

Live recovery remains BLOCKED on explicit approval for old-run handling and exact4-event cloud batch. Revalidate concurrently changing state before approval. No claim of automatic synchronization restored.
