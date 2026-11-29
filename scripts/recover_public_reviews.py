"""Plan by default; explicitly recover selected SQLite reviews into PostgreSQL/outbox.

Applying may let the existing scheduled publisher upload those events. Obtain
the owner's cloud approval first. Never calls S3, Snowflake, dbt or a DAG itself.
"""

import argparse
import hashlib
import json
import os

from src.ordering.public_review_sync import (
    event_identity,
    legacy_rows,
    payload_digest,
    review_identity,
    save_pg_review,
)
from src.ordering.public_reviews import _path
from src.warehouse.loader import connection


def recover(*, apply=False, expected_sha256=None, order_ids=()):
    path = _path()
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    rows = legacy_rows(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != before:
        raise ValueError("Review snapshot changed while reading; no recovery performed")
    selected = set(order_ids)
    if selected:
        rows = [row for row in rows if row[0] in selected]
        if {row[0] for row in rows} != selected:
            raise ValueError("An explicitly selected review is missing")
    if apply and (not selected or expected_sha256 != before):
        raise ValueError("Apply requires exact order IDs and the reviewed SQLite SHA256")
    plan = []
    with connection() as conn:
        if not apply:
            conn.execute("SET TRANSACTION READ ONLY")
        provisioned = conn.execute("SELECT to_regclass('public.public_ordering_review')").fetchone()[0] is not None
        if apply and not provisioned:
            raise ValueError("Apply approved migration 011 first; no review recovered")
        for oid, body, stamp in rows:
            parent = conn.execute("SELECT restaurant_id,source,source_dataset,order_status FROM fact_order WHERE order_id=%s", (oid,)).fetchone()
            if not parent or parent[1:] != ("live_web", "foody_public_ordering_v1", "DELIVERED"):
                raise ValueError("A selected review parent is not eligible; no batch committed")
            rid = review_identity(oid)
            event_id = event_identity(rid)
            result = save_pg_review(conn, oid, body, submitted_at=stamp) if apply else None
            plan.append({"order_id": oid, "review_id": rid, "event_id": event_id,
                         "restaurant_id": parent[0], "rating": body.rating, "created_at": stamp,
                         "payload_sha256": payload_digest(body),
                         "s3_key": "foody/events/v1/" + event_id + ".json",
                         "action": "REPLAY" if result and result["idempotent_replay"] else "INSERT"})
    return {"mode": "APPLIED_LOCAL_OUTBOX" if apply else "READ_ONLY_PLAN",
            "sqlite_sha256": before, "migration_required": not provisioned, "records": plan}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-sha256")
    parser.add_argument("--order-id", action="append", default=[])
    args = parser.parse_args()
    os.environ.setdefault("PGCONNECT_TIMEOUT", "5")
    try:
        print(json.dumps(recover(apply=args.apply, expected_sha256=args.expected_sha256, order_ids=args.order_id), ensure_ascii=False, indent=2))
    except Exception as error:
        # SDK/driver tracebacks can contain connection details or review content.
        print("Recovery stopped without a batch commit:", type(error).__name__)
        raise SystemExit(1) from None
