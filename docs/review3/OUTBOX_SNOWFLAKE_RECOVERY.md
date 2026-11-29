# Controlled recovery — awaiting owner approval for live mutations

Order: LIVE-IDEM-9413ad6d9dfe816889657e1a91903737939e85fb036ff8c72bb89c42ae8c3cf6, restaurant 1803, DELIVERED. Created 2026-11-29T09:18:13.035302Z; updated 09:18:59.004595Z.

| Sequence | Type | Event ID | Verified state |
|---|---|---|---|
|77|ORDER_CREATED|0d98f498-0e47-45ff-ba2d-ade16077c1df|Unpublished, attempts=0|
|78|STATUS_CHANGED|913ee26a-d25e-48d0-940a-92c61b4e9b4c|Unpublished, attempts=0|
|79|STATUS_CHANGED|b967516d-e5e3-4163-872c-7cadd6c9c612|Unpublished, attempts=0|
|80|ORDER_DELIVERED|abc3b9f4-391b-44bc-832e-cab0a4fc304d|Unpublished, attempts=0|

The configured Sales floor is 51, so these are not excluded by watermark. A fifth pending REVIEW_SUBMITTED event is NOT included in the proposed four-event Sales recovery. The whole pending queue must not be released blindly.

Read-only real cloud evidence: HEAD on each immutable configured-prefix/events/v1/<event-id>.json returned 404. FOODY.RAW.ORDERS and FOODY.STAGING.STG_ORDERS each contain zero matching order rows; FOODY.RAW.EVENT_INGEST_AUDIT has zero matching event rows. RAW live orders=42; latest business update 2026-11-28T10:27:59.789494; latest RAW load 10:28:35.876. STAGING live rows=42, latest business date Nov28. Querying FOODY.MART.MART_DAILY_SALES with the pipeline role returned Snowflake errno2003: unavailable/not authorized; not proof the table is missing. Mart acceptance BLOCKED until correct object/reader permissions verified.

Existing design: committed order/history trigger writes immutable outbox in the same transaction. Airflow's scoped publisher calls export_pending, locking rows with SKIP LOCKED. Failed S3 calls increment attempts and retain bounded error category. Successful publication commits its stable S3 key. Conditional PUT + content hash handles crash-after-PUT idempotently. ingest_sales(event_ids) validates the scoped canonical identities, explicitly selects the same immutable IDs, checks RAW identity/sequence/status/amount. Older events cannot overwrite newer sequence. Scoped dbt selects stg_orders/mart_daily_sales/mart_monthly_sales for affected restaurant/date groups. Receipts are acknowledged only after successful scoped build; dbt failure preserves retries. No parallel writer or new infrastructure was added.

Evidence: isolated tests exercise publication failure/retry, immutable object replay, missing/duplicate events, older sequence handling, receipt isolation, dbt failure without acknowledgement, and customer cancellation outbox atomics. They do NOT establish that real Snowflake recovered.

## Safe commands NOW (read only, from MAIN_ROOT)

```powershell
docker exec foody-full-demo-airflow-1 airflow dags list-runs -d foody_cloud_incremental
docker exec foody-full-demo-airflow-1 airflow tasks states-for-dag-run foody_cloud_incremental 'scheduled__2026-11-29T09:08:00+00:00'
docker exec foody-full-demo-airflow-1 airflow dags list --output json
```

The genuine checkout and CI/CD stay untouched. No unpause/replay/retry/clear/mark-failed command was executed. Do not start the generic loader without event_ids; its CLI default is broader than this approval scope.

## Exact proposed owner-approved finite batch (NOT EXECUTED)

First inspect active executors/processes and reconcile the old RUNNING run, preserving successful tasks. Pausing a DAG alone does not prove there is no old active task. If another writer/task can run, STOP: do not use the batch below. Request approval covering exactly the four UUIDs above, immutable S3 PUTs, RAW order/event audit mutations, scoped STAGING/mart dbt writes for restaurant1803/date2026-11-29 and per-event PostgreSQL receipts. No reviews or historical canonical reload.

After those prerequisites and explicit approval, this existing-pipeline snippet can be sent through `docker exec -i -w /app foody-full-demo-airflow-1 python -` (PowerShell here-string). It is intentionally not a blanket DAG unpause:

```python
from src.warehouse.loader import connection
from src.ordering.sales_automation import eligible_events, ingest_sales, refresh_marts
from src.ordering.event_export import export_pending
ids = ['0d98f498-0e47-45ff-ba2d-ade16077c1df',
       '913ee26a-d25e-48d0-940a-92c61b4e9b4c',
       'b967516d-e5e3-4163-872c-7cadd6c9c612',
       'abc3b9f4-391b-44bc-832e-cab0a4fc304d']
with connection() as conn:
    rows = eligible_events(conn, ids)
    assert len(rows) == 4
    assert all(r[2]['order']['restaurant_id'] == '1803' and str(r[2]['order']['date_key']) == '20261129' for r in rows)
    assert {r[2]['order']['order_id'] for r in rows} == {
        'LIVE-IDEM-9413ad6d9dfe816889657e1a91903737939e85fb036ff8c72bb89c42ae8c3cf6'}
    result = export_pending(conn, event_ids=ids, limit=4)
# Do not raise inside the transaction on an SDK failure: persist bounded attempts.
assert result.get('failed', 0) == 0 and result['status'] != 'DISABLED'
batch = ingest_sales(ids)
assert batch['groups'] == [{'date': '2026-11-29', 'restaurant_id': '1803'}]
print(refresh_marts(batch))
```

Then verify each stable S3 content hash, exactly one RAW order with latest sequence80/DELIVERED, all four unique audit IDs, one STAGING order, correct affected mart group, per-event receipts and unchanged unrelated event timestamps/attempts/counts. Repeat the SAME selected IDs to prove no duplicates/older-event regression, only if that replay is included in approval. Do not use audit presence alone as acceptance. Finally review/resume scheduled automation separately; leave the unrelated pending review untouched unless separately authorized.

Rollback for source deployment is the existing immutable accepted image; do not delete objects/RAW/history as rollback. No migration is necessary for sync investigation. Optional cancellation-reason migration is separate owner approval.


---

# Read-only recovery refresh — 2026-11-29

No live authorization was inferred from this audit. No DAG unpause/task-state update/replay/upload/MERGE/dbt build was executed.

Current pending IDs remain sequences77–80 above, plus unrelated review81 / 6da5be09-1fb2-5117-ae22-e7c48adb0687. All attempts0. Four order payloads pass the actual event validator. No other transaction held an outbox relation lock at observation time. There is no durable claimed flag in this design; publishing uses transaction locks/SKIP LOCKED. This point-in-time check does not authorize future concurrent writers.

Persisted DAG paused=1,active=1. Old run scheduled__2026-11-29T09:08:00+00:00 still running. Scheduler job4401 has fresh heartbeat; older LocalTaskJobs4397/4399/4400 finished. publish_committed_events remains up_for_retry; Sales publish/ingest success; dbt_sales_refresh only scheduled. No task-run/dbt worker was identified in the Foody container process scan; only scheduler-related processes. SequentialExecutor is configured. Treat the run as POTENTIALLY STALE, not conclusively abandoned across every possible external system. No current local task/lock proves there is no remote side effect later. Audit contains old unpause events on Nov27/28, but no pause event proving who/why caused the current pause. Do not attribute intent.

Fresh S3 HEAD:404 for all4 immutable keys. SELECT COUNT and DISTINCTCOUNT for the missing order in RAW/STAGING:0/0; all4 event IDs in ingest audit:0/0. These are successful real reads, not mocked results.

## Mart permission and partial-data clarification

Pipeline role cannot see MART table; this is an access boundary, not a missing-object conclusion. An authorized READ-ONLY session using the configured restricted dbt primary role with secondary roles disabled CAN see FOODY.MART.MART_DAILY_SALES. Restaurant1803/date2026-11-29 already has ONE historical aggregate row: total_orders1,delivered_orders1,delivered_revenue84592 VND. RAW and STAGING group counts/revenue match1/84592. Its existence does NOT prove the new order was loaded.

Canonical PostgreSQL has2 orders / delivered revenue124592 for that group. The missing order is DELIVERED,40000 VND. Therefore, assuming no new concurrent records, the exact expected post-recovery mart is total_orders2,delivered_orders2,delivered_revenue124592; new RAW order exactly once with amount40000/statusDELIVERED/latestsequence80. Existing historical order84592 must remain unchanged.

## Preconditions / abort / compensation

Before any owner-approved mutation, re-read these exact IDs and current counts, immutable key hashes, environment target and runtime processes/tasks. Resolve the ONE old run only after proving its jobs abandoned; preserve successful tasks, never clear/retry unrelated work. Keep DAG paused while selecting a finite batch. Ensure no concurrent scheduler/task/CLI writer can race. Approve precisely4 Sales event IDs, their S3 objects, RAW order/audit changes, restaurant1803/dateNov29 scoped STAGING/marts and their receipts. Review81 is excluded.

Existing finite-batch commands earlier in this document are proposals, NOT executed. Do not issue generic publisher/loader or blanket unpause. Stop on scope/ID/date/hash mismatch, collision, active worker, credential/permission error, unexpected row counts, failed build or unrelated event changes. A publisher retry reuses stable immutable keys; a failed build must not acknowledge receipts. On partial failure keep successful immutable evidence and bounded attempts, resume the same selected IDs only after approval. Never delete historical data/S3 objects to manufacture rollback. Source rollback uses retained images; none was rebuilt or replaced here.
