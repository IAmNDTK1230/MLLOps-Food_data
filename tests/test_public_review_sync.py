"""Disposable PostgreSQL + in-memory S3/Snowflake fixtures, never real cloud writes."""

import copy
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_ordering_web_fix import isolated_db as shared_ordering_db

from src import cloud_incremental as cloud
from src.cloud_foundation import CloudConfig
from src.ordering import public_review_sync as sync
from src.ordering.event_export import export_pending
from src.ordering.public_reviews import DemoReview
from src.ordering.service import change_status, create_order


@pytest.fixture
def isolated_db(monkeypatch):
    return shared_ordering_db.__wrapped__(monkeypatch)


def delivered(connect):
    from src.ordering.menu import list_menu

    with connect() as conn:
        variant = list_menu(conn, "145")[0]["variants"][0]["variant_id"]
        order = create_order(
            conn,
            "145",
            [{"variant_id": variant, "quantity": 1}],
            idempotency_key=uuid4().hex,
            public_demo=True,
        )
        for _ in range(3):
            change_status(conn, order["order_id"])
    return order["order_id"]


def test_pg_review_and_outbox_commit_once_without_ml_facts(isolated_db):
    oid = delivered(isolated_db)
    body = DemoReview(rating=5, aspects={"food": 4, "service": 5}, comment="Rất tốt")

    def submit(_):
        with isolated_db() as conn:
            return sync.save_pg_review(conn, oid, body, submitted_at="2026-11-27T13:14:53.541Z")

    with isolated_db() as conn:
        frozen = conn.execute("SELECT count(*) FROM fact_review_v2").fetchone()[0]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(submit, range(4)))
    assert sum(not x["idempotent_replay"] for x in rows) == 1
    with isolated_db() as conn:
        record = sync.read_pg_review(conn, oid)
        assert record["review_id"] == sync.review_identity(oid)
        assert record["restaurant_id"] == "145"
        assert (
            conn.execute(
                "SELECT count(*) FROM online_event_outbox WHERE entity_id=%s",
                (record["review_id"],),
            ).fetchone()[0]
            == 1
        )
        assert conn.execute("SELECT count(*) FROM fact_review_v2").fetchone()[0] == frozen
        feedback = sync.list_demo_feedback(conn, "145", date(2026, 11, 27), date(2026, 11, 27))
        assert any(
            r["review_id"] == record["review_id"] and r["review_text"] == "Rất tốt"
            for r in feedback
        )
    with pytest.raises(HTTPException):
        with isolated_db() as conn:
            sync.save_pg_review(conn, oid, DemoReview(rating=1))


def test_outbox_failure_rolls_back_review(isolated_db, monkeypatch):
    oid = delivered(isolated_db)
    monkeypatch.setattr(
        sync, "ensure_outbox", lambda *a: (_ for _ in ()).throw(RuntimeError("isolated failure"))
    )
    with pytest.raises(RuntimeError):
        with isolated_db() as conn:
            sync.save_pg_review(conn, oid, DemoReview(rating=5))
    with isolated_db() as conn:
        assert sync.read_pg_review(conn, oid) is None


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, **kwargs):
        key = kwargs["Key"]
        if key in self.objects:
            error = RuntimeError("existing immutable fixture")
            error.response = {"Error": {"Code": "PreconditionFailed"}}
            raise error
        self.objects[key] = kwargs["Body"]

    def get_object(self, **kwargs):
        data = self.objects[kwargs["Key"]]
        return {"Body": io.BytesIO(data), "ETag": '"' + hashlib.md5(data).hexdigest() + '"'}


class RawCursor:
    def __init__(self, event, rows=None, insert_lost=False):
        self.event, self.rows = event, list(rows or [])
        self.insert_lost = insert_lost
        self.sql, self.merges, self.params = [], 0, None

    def execute(self, sql, params=None):
        self.sql.append(sql)
        if sql == cloud.PUBLIC_REVIEW_MERGE_SQL:
            self.params, self.merges = params, self.merges + 1
            if not self.insert_lost:
                r = self.event["payload"]["review"]
                self.rows.append(
                    (
                        r["restaurant_id"],
                        r["order_id"],
                        r["rating"],
                        r["review_text"],
                        r["source_dataset"],
                        r["source_row_sha256"],
                    )
                )

    def fetchall(self):
        if ".ORDERS WHERE ORDER_ID" in self.sql[-1]:
            return [(self.event["restaurant_id"], "DELIVERED")]
        return self.rows


def fixture_event():
    body = DemoReview(rating=5, aspects={"food": 4}, comment="Phản hồi demo")
    oid = "LIVE-IDEM-" + "a" * 64
    rid = sync.review_identity(oid)
    record = {
        "review_id": rid,
        "order_id": oid,
        "restaurant_id": "1803",
        "rating": body.rating,
        "aspects": body.aspects.model_dump(),
        "comment": body.comment,
        "submitted_at": "2026-11-27T13:14:53.541000+00:00",
        "payload_sha256": sync.payload_digest(body),
    }
    eid = sync.event_identity(rid)
    return {
        "schema_version": 1,
        "event_id": eid,
        "event_sequence": 47,
        "event_type": "REVIEW_SUBMITTED",
        "entity_id": rid,
        "restaurant_id": "1803",
        "event_timestamp": record["submitted_at"],
        "payload": sync.event_payload(record, "Isolated AZ Tea"),
        "_s3_key": "foody/events/v1/" + eid + ".json",
        "_s3_etag": "fixture-etag",
    }


def test_public_raw_insert_replay_and_historical_collision_without_network():
    event = fixture_event()
    cloud.validate_event(event)
    _, items = cloud.collapse_events([event, event])
    item = items[event["entity_id"]]
    cursor = RawCursor(event)
    cloud.merge_review(cursor, item)
    assert cursor.params[0] == event["entity_id"]
    assert cursor.params[1] == "1803"
    assert cursor.params[7] == cursor.params[30] == "Phản hồi demo"
    assert cursor.params[20] == sync.DATASET
    assert cursor.params[22] == event["payload"]["review"]["source_row_sha256"]
    assert len(cursor.params) == cloud.PUBLIC_REVIEW_MERGE_SQL.count("%s") == 34
    assert "WHEN MATCHED" not in cloud.PUBLIC_REVIEW_MERGE_SQL
    cloud.merge_review(cursor, item)
    assert cursor.merges == 1
    for rows in [[("1803", "other-order", 1, "historical", "historical", None)], cursor.rows * 2]:
        with pytest.raises(ValueError):
            cloud.merge_review(RawCursor(event, rows=rows), item)
    with pytest.raises(ValueError):
        cloud.merge_review(RawCursor(event, insert_lost=True), item)


def test_selected_s3_read_never_lists_or_reads_unrelated_events(monkeypatch):
    event = fixture_event()
    key = event["_s3_key"]
    client = FakeS3()
    client.objects[key] = json.dumps(event, ensure_ascii=False).encode()
    client.objects["foody/events/v1/unapproved.json"] = b"not authorized"
    monkeypatch.setattr(cloud, "_s3_client", lambda: client)
    etag = hashlib.md5(client.objects[key]).hexdigest()
    result = cloud.read_events({key: etag}, event_ids=[event["event_id"]])
    assert len(result) == 1 and result[0]["event_id"] == event["event_id"]
    # This fake has no list API: broad discovery would fail this test.
    with pytest.raises(ValueError):
        cloud.read_events({}, event_ids=[])
    with pytest.raises(ValueError):
        cloud.read_events({key: "changed"}, event_ids=[event["event_id"]])


def test_publisher_selection_preserves_unrelated_pending_events(isolated_db):
    approved = delivered(isolated_db)
    other = delivered(isolated_db)
    with isolated_db() as conn:
        first = sync.save_pg_review(conn, approved, DemoReview(rating=5))
        second = sync.save_pg_review(conn, other, DemoReview(rating=4))
    client = FakeS3()
    config = CloudConfig(region="ap-southeast-2", bucket="isolated-test-bucket", prefix="foody")
    with isolated_db() as conn:
        result = export_pending(conn, config=config, client=client, event_ids=[first["event_id"]])
    assert result["published"] == 1 and len(client.objects) == 1
    with isolated_db() as conn:
        assert conn.execute(
            "SELECT published_at IS NULL FROM online_event_outbox WHERE event_id=%s",
            (second["event_id"],),
        ).fetchone()[0]
        assert (
            export_pending(conn, config=config, client=client, event_ids=[first["event_id"]])[
                "published"
            ]
            == 0
        )
    assert len(client.objects) == 1


@pytest.mark.parametrize("change", ["entity", "restaurant", "review", "checksum", "prediction"])
def test_public_event_cannot_change_identity_content_or_fake_ai(change):
    event = fixture_event()
    r = event["payload"]["review"]
    if change == "entity":
        event["entity_id"] = "wrong"
    if change == "restaurant":
        event["restaurant_id"] = "145"
    if change == "review":
        r["review_id"] = "historical-id"
    if change == "checksum":
        r["source_row_sha256"] = "0" * 64
    if change == "prediction":
        r["overall_sentiment"] = "POSITIVE"
    with pytest.raises(ValueError):
        cloud.validate_event(event)


def test_no_audit_acknowledgement_when_raw_row_is_not_inserted(monkeypatch):
    event = fixture_event()

    class Connection(RawCursor):
        rowcount = 1
        committed = False
        rolled_back = False

        def cursor(self):
            return self

        def fetchone(self):
            return (0,)

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            pass

    conn = Connection(event, insert_lost=True)
    monkeypatch.setattr(cloud, "snowflake_connection", lambda: conn)
    monkeypatch.setattr(cloud, "read_events", lambda processed: [event])
    with pytest.raises(ValueError):
        cloud.load_incremental_events()
    assert conn.rolled_back and not conn.committed
    assert not any("MERGE INTO" in sql and "EVENT_INGEST_AUDIT" in sql for sql in conn.sql)


def test_existing_publisher_and_raw_mapping_with_safe_retry(isolated_db):
    oid = delivered(isolated_db)
    with isolated_db() as conn:
        record = sync.save_pg_review(
            conn, oid, DemoReview(rating=4, aspects={"packaging": 3}, comment="Đóng gói ổn")
        )
    client = FakeS3()
    config = CloudConfig(region="ap-southeast-2", bucket="isolated-test-bucket", prefix="foody")
    with isolated_db() as conn:
        export_pending(conn, config=config, client=client, limit=1000)
        conn.rollback()  # simulate a crash after PUT, before publication bookkeeping commits
    prior = copy.deepcopy(client.objects)
    with isolated_db() as conn:
        export_pending(conn, config=config, client=client, limit=1000)
    assert client.objects == prior
    key = f"foody/events/v1/{record['event_id']}.json"
    event = json.loads(client.objects[key])
    event.update(_s3_key=key, _s3_etag=hashlib.md5(client.objects[key]).hexdigest())
    cloud.validate_event(event)
    _, collapsed = cloud.collapse_events([event, event])
    cursor = RawCursor(event)
    cloud.merge_review(cursor, collapsed[record["review_id"]])
    assert cursor.params[0] == record["review_id"]
    assert cursor.params[1] == "145"
    assert cursor.params[7] == cursor.params[30] == "Đóng gói ổn"
    assert len(cursor.params) == cloud.PUBLIC_REVIEW_MERGE_SQL.count("%s") == 34
    assert "WHEN MATCHED" not in cloud.PUBLIC_REVIEW_MERGE_SQL
    assert event["payload"]["review"]["customer_aspect_ratings"]["packaging"] == 3
    assert event["payload"]["review"]["absa_model_version"] is None
    cloud.merge_review(cursor, collapsed[record["review_id"]])
    assert cursor.merges == 1  # replay verifies actual RAW contents; never overwrites
    with pytest.raises(ValueError):
        cloud.merge_review(
            RawCursor(event, rows=[("145", oid, 1, "historical", "historical", None)]),
            collapsed[record["review_id"]],
        )
    with pytest.raises(ValueError):
        cloud.merge_review(RawCursor(event, insert_lost=True), collapsed[record["review_id"]])


def test_selected_legacy_recovery_is_hash_guarded_and_repeatable(
    isolated_db, monkeypatch, tmp_path
):
    from scripts import recover_public_reviews as recovery
    from src.ordering import public_reviews

    oid = delivered(isolated_db)
    path = tmp_path / "legacy.sqlite3"
    monkeypatch.setenv("FOODY_PUBLIC_REVIEW_DB", str(path))
    monkeypatch.setenv("FOODY_PUBLIC_REVIEW_STORAGE", "sqlite")
    public_reviews.save_review(oid, DemoReview(rating=5, comment="Legacy feedback"))
    original = path.read_bytes()
    monkeypatch.setattr(recovery, "connection", isolated_db)
    plan = recovery.recover()
    assert plan["mode"] == "READ_ONLY_PLAN"
    with pytest.raises(ValueError):
        recovery.recover(apply=True, expected_sha256="wrong", order_ids=[oid])
    one = recovery.recover(apply=True, expected_sha256=plan["sqlite_sha256"], order_ids=[oid])
    two = recovery.recover(apply=True, expected_sha256=plan["sqlite_sha256"], order_ids=[oid])
    assert one["records"][0]["action"] == "INSERT"
    assert two["records"][0]["action"] == "REPLAY"
    assert path.read_bytes() == original


def test_feedback_can_be_rendered_without_ai():
    from streamlit.testing.v1 import AppTest

    def display():
        from src.ui.business_view import render_demo_feedback

        render_demo_feedback(
            [
                {
                    "review_id": "public_review_fixture",
                    "created_at": "2026-11-27",
                    "rating": 5,
                    "review_text": "Phản hồi khách hàng",
                    "customer_aspect_ratings": {"food": 4},
                }
            ]
        )

    app = AppTest.from_function(display, default_timeout=20).run()
    assert not app.exception
    assert any("Phản hồi khách hàng" in row.value for row in app.markdown)


def test_automatic_publication_preserves_unrelated_pending_events(isolated_db, monkeypatch):
    from src.ordering import event_export
    from src.ordering import review_automation as auto

    oid = delivered(isolated_db)
    with isolated_db() as conn:
        record = sync.save_pg_review(conn, oid, DemoReview(rating=5, comment="Scheduled fixture"))
        before = conn.execute(
            "SELECT event_id,published_at,attempts FROM online_event_outbox WHERE event_type<>'REVIEW_SUBMITTED' ORDER BY event_id"
        ).fetchall()
    client = FakeS3()
    config = CloudConfig(region="ap-southeast-2", bucket="isolated-test-bucket", prefix="foody")
    monkeypatch.setattr(auto, "connection", isolated_db)
    monkeypatch.setattr(event_export, "s3_client", lambda config: client)
    monkeypatch.setattr(CloudConfig, "from_env", lambda: config)
    result = auto.publish_reviews()
    assert record["event_id"] in result["event_ids"]
    assert all(
        json.loads(body)["event_type"] == "REVIEW_SUBMITTED" for body in client.objects.values()
    )
    with isolated_db() as conn:
        assert (
            before
            == conn.execute(
                "SELECT event_id,published_at,attempts FROM online_event_outbox WHERE event_type<>'REVIEW_SUBMITTED' ORDER BY event_id"
            ).fetchall()
        )
        conn.execute(
            "INSERT INTO live_sync_state(entity_type,entity_id,cloud_status) VALUES ('review',%s,'SYNCED')",
            (record["review_id"],),
        )
        assert record["event_id"] not in [r[0] for r in auto.eligible_events(conn)]
