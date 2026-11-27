"""Verify scheduled cloud acceptance; replay checks always roll back. Never triggers DAGs."""

import json
import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import boto3
import psycopg
import snowflake.connector

from src import cloud_incremental as cloud

REPORTS = Path("reports/implementation")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig").removesuffix("\\n"))


def connect_role(role):
    c = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        role=role,
        warehouse="FOODY_WH",
        database="FOODY",
        autocommit=False,
        login_timeout=15,
        network_timeout=15,
        session_parameters={"TIMEZONE": "UTC", "LOCK_TIMEOUT": 30},
    )
    c.cursor().execute("USE SECONDARY ROLES NONE")
    return c


def main():
    result = {"observed_at_utc": datetime.now(UTC).isoformat()}
    before = read_json(REPORTS / "cloud_acceptance_pg_before.json")
    with psycopg.connect(os.environ["FOODY_DATABASE_URL"]) as pg:
        pg.execute("SET TRANSACTION READ ONLY")
        current = {}
        for table, key in [
            ("fact_order", "order_id"),
            ("fact_review_v2", "review_id"),
            ("fact_review_aspect", "review_id"),
        ]:
            current[table] = dict(
                zip(
                    ("rows", "fingerprint"),
                    pg.execute(
                        f"SELECT COUNT(*),md5(string_agg(md5(to_jsonb(t)::text),'' ORDER BY t.{key},to_jsonb(t)::text)) FROM {table} t"
                    ).fetchone(),
                    strict=False,
                )
            )
            assert current[table] == before[table], table + " changed"
        event_hash = pg.execute(
            "SELECT md5(string_agg(md5(jsonb_build_array(event_id,event_sequence,event_type,entity_id,restaurant_id,event_timestamp,payload)::text),'' ORDER BY event_sequence)) FROM online_event_outbox"
        ).fetchone()[0]
        assert event_hash == before["event_identity_fingerprint"]
        pending = pg.execute(
            "SELECT COUNT(*) FROM online_event_outbox WHERE published_at IS NULL"
        ).fetchone()[0]
        assert pending == 0
        outbox = pg.execute(
            "SELECT event_id,event_sequence,event_type,entity_id,s3_object_key,payload FROM online_event_outbox ORDER BY event_sequence"
        ).fetchall()
    result["postgres"] = {
        "unchanged": current,
        "event_identity_unchanged": True,
        "pending": pending,
    }

    s3 = boto3.client("s3")
    objects = {}
    for page in s3.get_paginator("list_objects_v2").paginate(
        Bucket=cloud.BUCKET, Prefix=cloud.S3_PREFIX
    ):
        objects.update(
            {o["Key"]: {"etag": o["ETag"], "size": o["Size"]} for o in page.get("Contents", [])}
        )
    original = read_json(REPORTS / "cloud_preserved_credentials_probe.json")["s3"]["objects"]
    assert all(objects[o["key"]] == {"etag": o["etag"], "size": o["size"]} for o in original)
    assert all(e[4] in objects for e in outbox)
    result["s3"] = {
        "original_objects_unchanged": len(original),
        "object_count": len(objects),
        "published_outbox_objects": len(outbox),
    }

    conn = cloud.snowflake_connection()
    cursor = conn.cursor()
    try:
        result["pipeline_role"] = cursor.execute(
            "SELECT CURRENT_ROLE(),CURRENT_SECONDARY_ROLES()"
        ).fetchone()
        baseline = read_json(REPORTS / "cloud_warehouse_before.json")["tables"]
        result["raw"] = {}
        for table, key, pg_table in [
            ("ORDERS", "ORDER_ID", "fact_order"),
            ("REVIEWS", "REVIEW_ID", "fact_review_v2"),
        ]:
            fields = ",".join('"' + x + '"' for x in baseline[table]["columns"])
            history = cursor.execute(
                f"SELECT COUNT(*),HASH_AGG({fields}) FROM FOODY.RAW.{table} WHERE COALESCE(SOURCE,'')<>'live_web'"
            ).fetchone()
            assert history == (
                baseline[table]["historical_rows"],
                baseline[table]["historical_hash"],
            )
            total, unique = cursor.execute(
                f"SELECT COUNT(*),COUNT(DISTINCT {key}) FROM FOODY.RAW.{table}"
            ).fetchone()
            staged = cursor.execute(f"SELECT COUNT(*) FROM FOODY.STAGING.STG_{table}").fetchone()[0]
            assert total == unique == staged == current[pg_table]["rows"]
            result["raw"][table] = {
                "rows": total,
                "unique_ids": unique,
                "staging_rows": staged,
                "historical_fingerprint_unchanged": True,
            }
        audit = cursor.execute(
            "SELECT EVENT_ID,S3_KEY,S3_ETAG,EVENT_SEQUENCE FROM FOODY.RAW.EVENT_INGEST_AUDIT"
        ).fetchall()
        assert len(audit) == len({a[0] for a in audit}) == len(outbox) == len(objects)
        assert {a[0] for a in audit} == {str(e[0]) for e in outbox}
        result["event_audit"] = {"rows": len(audit), "unique_event_ids": len(audit)}
        latest_payloads = {}
        for event in outbox:
            kind = "review" if event[2] == "REVIEW_SUBMITTED" else "order"
            latest_payloads[(kind, event[3])] = event
        result["latest_payload_matches"] = []
        for (kind, identity), event in latest_payloads.items():
            payload = event[5][kind]
            if kind == "order":
                actual = cursor.execute(
                    "SELECT ORDER_STATUS,RESTAURANT_ID,SALES_AMOUNT,TOTAL_AMOUNT,DATE_KEY,CANONICAL_ORDER_ID,LAST_EVENT_SEQUENCE FROM FOODY.RAW.ORDERS WHERE ORDER_ID=%s",
                    (identity,),
                ).fetchone()
                expected = (
                    payload["order_status"],
                    str(payload["restaurant_id"]),
                    Decimal(str(payload["sales_amount"])),
                    Decimal(str(payload["total_amount"])),
                    str(payload["date_key"]),
                    identity,
                    event[1],
                )
            else:
                actual = cursor.execute(
                    "SELECT ORDER_ID,CANONICAL_ORDER_ID,RATING,REVIEW_TEXT,OVERALL_SENTIMENT,RELEVANCE_LABEL,ABSA_MODEL_VERSION,DATE_KEY,LAST_EVENT_SEQUENCE FROM FOODY.RAW.REVIEWS WHERE REVIEW_ID=%s",
                    (identity,),
                ).fetchone()
                expected = (
                    payload["order_id"],
                    payload["order_id"],
                    Decimal(str(payload["rating"])),
                    payload["review_text"],
                    payload.get("overall_sentiment"),
                    payload.get("relevance_label"),
                    payload.get("absa_model_version"),
                    str(payload["date_key"]),
                    event[1],
                )
            assert actual == expected, (kind, identity, "latest payload mismatch")
            result["latest_payload_matches"].append(
                {"type": kind, "id": identity, "event_sequence": event[1], "status": "PASS"}
            )

        class NoDownloads:
            def get_paginator(self, *args, **kwargs):
                return s3.get_paginator(*args, **kwargs)

            def get_object(self, **kwargs):
                raise AssertionError("Audited event was downloaded")

        original_factory = cloud._s3_client
        cloud._s3_client = lambda: NoDownloads()
        try:
            assert cloud.read_events({a[1]: a[2] for a in audit}) == []
        finally:
            cloud._s3_client = original_factory
        result["audited_object_downloads"] = 0
    finally:
        conn.close()

    latest = {}
    for e in outbox:
        entity = "review" if e[2] == "REVIEW_SUBMITTED" else "order"
        latest[(entity, e[3])] = e
    mart = connect_role("FOODY_AI_READER")
    result["entities"] = []
    try:
        c = mart.cursor()
        for (kind, identity), event in latest.items():
            payload = event[5][kind]
            table = "ORDERS" if kind == "order" else "REVIEWS"
            key = kind.upper() + "_ID"
            row = c.execute(
                f"SELECT {key},RESTAURANT_ID,CANONICAL_ORDER_ID FROM FOODY.STAGING.STG_{table} WHERE {key}=%s",
                (identity,),
            ).fetchall()
            assert len(row) == 1 and row[0][1] == str(payload["restaurant_id"])
            assert row[0][2] == (identity if kind == "order" else payload["order_id"])
            rid = str(payload["restaurant_id"])
            field = "order_date" if kind == "order" else "review_date"
            month = c.execute(
                f"SELECT DATE_TRUNC('month',{field})::DATE FROM FOODY.STAGING.STG_{table} WHERE {key}=%s",
                (identity,),
            ).fetchone()[0]
            if kind == "order":
                expected = c.execute(
                    "SELECT COUNT(*),SUM(CASE WHEN UPPER(order_status)='DELIVERED' THEN COALESCE(total_amount,sales_amount) ELSE 0 END) FROM FOODY.STAGING.STG_ORDERS WHERE restaurant_id=%s AND DATE_TRUNC('month',order_date)::DATE=%s",
                    (rid, month),
                ).fetchone()
                actual = c.execute(
                    "SELECT total_orders,delivered_revenue FROM FOODY.MART.MART_MONTHLY_SALES WHERE restaurant_id=%s AND sales_month::DATE=%s",
                    (rid, month),
                ).fetchone()
            else:
                expected = c.execute(
                    "SELECT COUNT(*),SUM(CASE WHEN is_valid_sentiment AND overall_sentiment='NEGATIVE' THEN 1 ELSE 0 END) FROM FOODY.STAGING.STG_REVIEWS WHERE restaurant_id=%s AND DATE_TRUNC('month',review_date)::DATE=%s",
                    (rid, month),
                ).fetchone()
                actual = c.execute(
                    "SELECT total_reviews,COALESCE(negative_reviews,0) FROM FOODY.MART.MART_CROSS_ANALYSIS WHERE restaurant_id=%s AND analysis_month::DATE=%s",
                    (rid, month),
                ).fetchone()
            assert actual == expected, (kind, identity, actual, expected)
            result["entities"].append(
                {
                    "type": kind,
                    "id": identity,
                    "restaurant_id": rid,
                    "month": str(month),
                    "canonical_link": row[0][2],
                    "raw_staging_identity": "PASS",
                    "mart_membership": "joined from STAGING; MART stores aggregates",
                    "mart_values": actual,
                    "mart_reference_values": expected,
                }
            )
    finally:
        mart.close()

    # Reuse actual immutable events. All test statements, including the lock, roll back.
    target = "LIVE-20261123-4941C42A39F6"
    older = next(e for e in outbox if e[2] == "ORDER_CREATED" and e[3] == target)
    newest = latest[("order", target)]
    conn = cloud.snowflake_connection()
    c = conn.cursor()
    result["replay"] = []
    try:
        c.execute("BEGIN")
        c.execute(
            "UPDATE FOODY.RAW.EVENT_PIPELINE_LOCK SET LOCK_TOKEN=UUID_STRING() WHERE LOCK_ID=1"
        )
        original = c.execute(
            "SELECT * FROM FOODY.RAW.ORDERS WHERE ORDER_ID=%s", (target,)
        ).fetchone()
        for source, label in [(older, "older ORDER_CREATED"), (newest, "same latest event")]:
            event = json.loads(s3.get_object(Bucket=cloud.BUCKET, Key=source[4])["Body"].read())
            event["_s3_key"] = source[4]
            cloud.merge_order(c, {"event": event, "order": event["payload"]["order"]})
            affected = c.rowcount
            after = c.execute(
                "SELECT * FROM FOODY.RAW.ORDERS WHERE ORDER_ID=%s", (target,)
            ).fetchone()
            assert after == original
            result["replay"].append(
                {
                    "case": label,
                    "event_sequence": source[1],
                    "affected_rows": affected,
                    "complete_row_unchanged": True,
                }
            )
    finally:
        conn.rollback()
        conn.close()

    dbt = read_json(Path("/app/dbt_foody/foody_analytics/target/run_results.json"))
    assert len(dbt["results"]) == 19 and all(
        r["status"] in ("success", "pass") for r in dbt["results"]
    )
    result["dbt"] = {
        "generated_at": dbt["metadata"]["generated_at"],
        "invocation_id": dbt["metadata"]["invocation_id"],
        "results": [
            {"id": r["unique_id"], "status": r["status"], "failures": r.get("failures")}
            for r in dbt["results"]
        ],
    }
    sessions = [
        json.loads(line)
        for line in Path("outputs/airflow/cloud_dbt_sessions.jsonl").read_text().splitlines()
    ]
    assert sessions and all(
        r["role"] == "FOODY_DBT" and r["secondary_roles"]["roles"] == "" for r in sessions
    )
    result["restricted_dbt_sessions"] = sessions
    result["status"] = "PASS"
    (REPORTS / "cloud_acceptance_verified.json").write_text(
        json.dumps(result, indent=2, default=str) + "\n"
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "raw_counts": {k: v["rows"] for k, v in result["raw"].items()},
                "pending_events": pending,
                "s3_objects": len(objects),
                "audited_events": len(audit),
                "dbt_results": len(dbt["results"]),
                "verified_entities": len(result["entities"]),
                "replay": result["replay"],
            },
            default=str,
        )
    )


if __name__ == "__main__":
    main()
