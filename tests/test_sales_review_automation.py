"""Separate Sales/Review scopes with disposable PostgreSQL and fake cloud clients."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_ordering_web_fix import isolated_db as shared_db
from test_public_review_sync import FakeS3, delivered

from src import cloud_incremental as cloud
from src.cloud_foundation import CloudConfig
from src.ordering import event_export, public_review_sync, sales_automation
from src.ordering.public_reviews import DemoReview
from src.ordering.service import change_status, create_order


@pytest.fixture
def isolated_db(monkeypatch):
    return shared_db.__wrapped__(monkeypatch)


def test_comment_only_preserves_null_and_hash():
    body = DemoReview(comment="Chỉ nhận xét")
    assert body.rating is None
    assert all(value is None for value in body.aspects.model_dump().values())
    record = {
        "order_id": "LIVE-IDEM-fixture",
        "restaurant_id": "1803",
        "rating": None,
        "comment": body.comment,
        "aspects": body.aspects.model_dump(),
        "submitted_at": "2026-11-28T01:00:00Z",
        "payload_sha256": public_review_sync.payload_digest(body),
    }
    record["review_id"] = public_review_sync.review_identity(record["order_id"])
    event = {
        "schema_version": 1,
        "event_sequence": 100,
        "event_type": "REVIEW_SUBMITTED",
        "event_id": public_review_sync.event_identity(record["review_id"]),
        "entity_id": record["review_id"],
        "restaurant_id": "1803",
        "payload": public_review_sync.event_payload(record, "Fixture"),
    }
    cloud.validate_event(event)
    assert event["payload"]["review"]["rating"] is None
    with pytest.raises(ValidationError):
        DemoReview(comment=" ")


def test_sales_publisher_never_consumes_review_events(isolated_db, monkeypatch):
    oid = delivered(isolated_db)
    with isolated_db() as c:
        public_review_sync.save_pg_review(c, oid, DemoReview(comment="Comment only fixture"))
        before = c.execute(
            "SELECT event_id,published_at,attempts FROM online_event_outbox WHERE event_type='REVIEW_SUBMITTED' ORDER BY event_id"
        ).fetchall()
    client = FakeS3()
    config = CloudConfig(region="ap-southeast-2", bucket="isolated-test-bucket", prefix="foody")
    monkeypatch.setenv("FOODY_PUBLIC_SALES_MIN_SEQUENCE", "1")
    monkeypatch.setattr(sales_automation, "connection", isolated_db)
    monkeypatch.setattr(event_export, "s3_client", lambda _: client)
    monkeypatch.setattr(CloudConfig, "from_env", lambda: config)
    batch = sales_automation.publish_sales()
    assert batch["event_ids"]
    assert all(
        json.loads(value)["event_type"] in sales_automation.KINDS
        for value in client.objects.values()
    )
    with isolated_db() as c:
        assert (
            before
            == c.execute(
                "SELECT event_id,published_at,attempts FROM online_event_outbox WHERE event_type='REVIEW_SUBMITTED' ORDER BY event_id"
            ).fetchall()
        )


def test_new_status_remains_eligible_after_order_created_receipt(isolated_db, monkeypatch):
    from src.ordering.menu import list_menu

    monkeypatch.setenv("FOODY_PUBLIC_SALES_MIN_SEQUENCE", "1")
    with isolated_db() as c:
        variant = list_menu(c, "145")[0]["variants"][0]["variant_id"]
        oid = create_order(
            c,
            "145",
            [{"variant_id": variant, "quantity": 1}],
            idempotency_key=uuid4().hex,
            public_demo=True,
        )["order_id"]
        eid = c.execute(
            "SELECT event_id FROM online_event_outbox WHERE entity_id=%s", (oid,)
        ).fetchone()[0]
        # This shared disposable DB may contain >100 earlier fixture events.
        # Scope this assertion to its own new sequence, not the first batch page.
        floor = c.execute(
            "SELECT event_sequence FROM online_event_outbox WHERE event_id=%s", (eid,)
        ).fetchone()[0]
        monkeypatch.setenv("FOODY_PUBLIC_SALES_MIN_SEQUENCE", str(floor))
        c.execute(
            "INSERT INTO live_sync_state(entity_type,entity_id,cloud_status) VALUES ('order',%s,'SYNCED')",
            ("outbox:" + eid,),
        )
        change_status(c, oid)
        selected = [r[0] for r in sales_automation.eligible_events(c)]
        assert eid not in selected
        next_id = c.execute(
            "SELECT event_id FROM online_event_outbox WHERE entity_id=%s AND event_type='STATUS_CHANGED'",
            (oid,),
        ).fetchone()[0]
        assert next_id in selected
        # Leave no due public progression work for other shared disposable-DB tests.
        change_status(c, oid)
        change_status(c, oid)


def test_dbt_failure_never_acknowledges_sales(monkeypatch):
    monkeypatch.setattr(
        sales_automation.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1)
    )
    monkeypatch.setattr(
        sales_automation, "connection", lambda: pytest.fail("No receipt after dbt failure")
    )
    with pytest.raises(RuntimeError):
        sales_automation.refresh_marts(
            {"event_ids": ["selected"], "groups": [{"date": "2026-11-28", "restaurant_id": "1803"}]}
        )


def test_scoped_dbt_has_no_full_refresh_or_broad_selection(monkeypatch):
    def command(args, **kwargs):
        assert "--full-refresh" not in args
        selected = args[args.index("--select") + 1 : args.index("--vars")]
        assert selected == ["stg_orders", "mart_daily_sales", "mart_monthly_sales"]
        assert json.loads(args[-1])["foody_live_sales_groups"] == [
            {"date": "2026-11-28", "restaurant_id": "1803"}
        ]
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(sales_automation.subprocess, "run", command)
    with pytest.raises(RuntimeError):
        sales_automation.refresh_marts(
            {"event_ids": ["selected"], "groups": [{"date": "2026-11-28", "restaurant_id": "1803"}]}
        )
