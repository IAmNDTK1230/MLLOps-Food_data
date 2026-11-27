import json
from datetime import UTC, datetime

import pytest

from src import cloud_incremental as cloud
from src.monitoring.cloud_pipeline import cloud_snapshot


def event(sequence=1, status="CREATED"):
    return {
        "schema_version": 1,
        "event_id": f"e{sequence}",
        "event_sequence": sequence,
        "event_type": "ORDER_CREATED",
        "payload": {
            "order": {
                "order_id": "live-1",
                "restaurant_id": "145",
                "date_key": 20261123,
                "order_status": status,
                "created_at": "2026-11-23T00:00:00Z",
                "updated_at": "2026-11-23T00:01:00Z",
            }
        },
        "_s3_key": f"{sequence}.json",
        "_s3_etag": "etag",
    }


def test_sequence_collapse_is_order_independent():
    a, b = event(9, "DELIVERED"), event(1)
    for items in ([a, b], [b, a], [a, b, a]):
        orders, reviews = cloud.collapse_events(items)
        assert orders["live-1"]["order"]["order_status"] == "DELIVERED"
        assert orders["live-1"]["event_sequence"] == 9


@pytest.mark.parametrize(
    "sql,stamp", [(cloud.ORDER_MERGE_SQL, "UPDATED_AT"), (cloud.REVIEW_MERGE_SQL, "CREATED_AT")]
)
def test_persistent_sequence_guard_and_legacy_timestamp(sql, stamp):
    assert "s.LAST_EVENT_SEQUENCE > t.LAST_EVENT_SEQUENCE" in sql
    assert (
        "s.CREATED_AT >= t.CREATED_AT"
        if stamp == "CREATED_AT"
        else "COALESCE(s.UPDATED_AT,s.CREATED_AT) >= COALESCE(t.UPDATED_AT,t.DELIVERED_AT,t.CANCELLED_AT,t.CREATED_AT)"
    ) in sql
    assert "LAST_EVENT_SEQUENCE = s.LAST_EVENT_SEQUENCE" in sql
    assert "s.LAST_EVENT_ID" in sql.split("WHEN NOT MATCHED")[1]


def test_processed_objects_are_not_downloaded(monkeypatch):
    class S3:
        def get_paginator(self, name):
            return self

        def paginate(self, **kwargs):
            return [{"Contents": [{"Key": "1.json", "ETag": '"etag"'}]}]

        def get_object(self, **kwargs):
            raise AssertionError("Already processed object was downloaded")

    monkeypatch.setattr(cloud, "_s3_client", S3)
    assert cloud.read_events({"1.json": "etag"}) == []
    with pytest.raises(ValueError, match="immutable"):
        cloud.read_events({"1.json": "different"})


@pytest.mark.parametrize(
    "change",
    [{"schema_version": 2}, {"event_sequence": 0}, {"event_id": None}, {"event_type": "UNKNOWN"}],
)
def test_unknown_event_is_not_silently_acknowledged(change):
    value = event()
    value.update(change)
    with pytest.raises(ValueError):
        cloud.validate_event(value)


def test_merge_preserves_canonical_fields_and_business_date():
    class Cursor:
        def execute(self, sql, params):
            self.sql, self.params = sql, params

    value = event()
    value["payload"]["order"]["restaurant_name"] = "Starbucks"
    cursor = Cursor()
    cloud.merge_order(cursor, {"event": value, "order": value["payload"]["order"]})
    assert cursor.sql.count("%s") == len(cursor.params) == 20
    assert cursor.params[15] == "live-1"
    assert cursor.params[16] == "2026-11-23"
    assert cursor.params[-2:] == (1, "e1")


def test_missing_observations_never_claim_healthy(tmp_path):
    assert cloud_snapshot(tmp_path)["status"] == "DEGRADED"


def test_stale_or_failed_pipeline_is_not_healthy(tmp_path):
    from src.monitoring.cloud_pipeline import STAGES

    for stage in STAGES:
        (tmp_path / (stage + ".json")).write_text(
            json.dumps(
                {
                    "status": "SUCCESS",
                    "run_id": "r1",
                    "last_success_utc": "2026-11-22T00:00:00+00:00",
                }
            )
        )
    assert cloud_snapshot(tmp_path, datetime(2026, 11, 23, tzinfo=UTC))["status"] == "DEGRADED"
    (tmp_path / "snowflake_load.json").write_text('{"status":"FAILED"}')
    assert cloud_snapshot(tmp_path)["status"] == "ERROR"


def test_transaction_rolls_back_and_never_audits_after_failure(monkeypatch):
    class Connection:
        rowcount = 1

        def __init__(self):
            self.sql = []
            self.rolled_back = False
            self.committed = False

        def cursor(self):
            return self

        def execute(self, sql, *args):
            self.sql.append(sql)

        def fetchall(self):
            return []

        def fetchone(self):
            return (0,)

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            pass

    conn = Connection()
    monkeypatch.setattr(cloud, "snowflake_connection", lambda: conn)
    monkeypatch.setattr(cloud, "read_events", lambda processed: [event()])
    monkeypatch.setattr(
        cloud, "merge_order", lambda *args: (_ for _ in ()).throw(RuntimeError("failure"))
    )
    with pytest.raises(RuntimeError):
        cloud.load_incremental_events()
    assert conn.rolled_back and not conn.committed
    assert conn.sql[0] == "BEGIN"
    assert "EVENT_PIPELINE_LOCK" in conn.sql[1]
    assert not any("MERGE INTO" in sql for sql in conn.sql)
