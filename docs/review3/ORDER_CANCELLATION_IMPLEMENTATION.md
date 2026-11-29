# Customer cancellation — SOURCE FIXED, not live deployed

Existing states are PENDING, PREPARING, DELIVERING, DELIVERED, CANCELLED. No CONFIRMED/COMPLETED enum was added. The customer button appears only for PENDING/PREPARING with a session-held per-order capability, and opens a confirmation dialog. Actual backend state remains authoritative.

POST /ordering/orders/{order_id}/customer-cancel requires X-Foody-Order-Secret, derived using the existing private tracking key; invitation code/operator token/order-ID guessing do not grant ownership. The order must have source=live_web and source_dataset=foody_public_ordering_v1. Server-side row lock plus conditional UPDATE on the previous status serialize cancellation against delivery. A cancelled retry is idempotent; a stale expected status or a delivering/delivered order returns 409. Transaction rollback preserves the original state on errors. Existing fact_order trigger emits ORDER_CANCELLED in the same PostgreSQL transaction; history and cancelled_at are retained. Existing delivered-only revenue filters exclude cancelled orders.

Optional reason: validated <=300 characters, no controls, stored only if the existing schema supports order_status_history.cancellation_reason. sql/postgres/migrations/013_customer_cancel_reason.sql is an additive proposal tested ONLY on the isolated tmpfs database. It has NOT been applied to accepted PostgreSQL. Without owner-approved migration the UI omits the optional reason field and plain cancellation works; submitting a nonempty reason fails explicitly rather than discarding it.

Executed isolated database checks cover PENDING/PREPARING, delivery rejection, wrong/missing/other-order capability, nonpublic order rejection, concurrent duplicate cancellation, one cancellation event, timestamp/history/reason, and four races against PREPARING→DELIVERING. Existing operator status handling remains unchanged. API and Streamlit confirmation checks are tracked separately in SYSTEM_STATUS_ACCEPTANCE.md. No live order was cancelled.

Files: src/ordering/customer_cancel.py; src/ordering/service.py; app/api.py; app/ordering.py; optional SQL migration; tests/test_customer_cancel_health.py.
