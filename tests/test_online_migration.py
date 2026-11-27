"""Offline rollout and immutable outbox contracts; cloud PASS is never simulated."""

import io
import os
from uuid import uuid4

import pytest

from src.cloud_foundation import CloudConfig
from src.online_config import (
    AnalyticsNotAccepted,
    OnlineConfig,
)
from src.ordering.event_export import publish_immutable


def test_snowflake_selection_never_reaches_postgres(monkeypatch):
    monkeypatch.setenv("ANALYTICS_BACKEND", "snowflake")
    monkeypatch.setenv("FOODY_MODE", "local")
    monkeypatch.setattr("src.security.audit.security_event", lambda *a, **k: None)
    from src.sales.service import sales_answer

    class NoPostgres:
        def execute(self, *a, **k):
            pytest.fail("Snowflake selection reached PostgreSQL")

    with pytest.raises(AnalyticsNotAccepted, match="No PostgreSQL fallback"):
        sales_answer(NoPostgres(), "145", "Revenue?")
    monkeypatch.setenv("FOODY_MODE", "cloud")
    monkeypatch.setenv("ANALYTICS_BACKEND", "postgres")
    with pytest.raises(AnalyticsNotAccepted):
        OnlineConfig.from_env()


def test_immutable_event_retry_and_conflict():
    class AlreadyExists(Exception):
        response = {"Error": {"Code": "PreconditionFailed"}}

    class S3:
        body = None

        def put_object(self, **kwargs):
            assert kwargs["IfNoneMatch"] == "*"
            if self.body is not None:
                raise AlreadyExists()
            self.body = kwargs["Body"]

        def get_object(self, **kwargs):
            return {"Body": io.BytesIO(self.body)}

    client = S3()
    config = CloudConfig(region="ap-southeast-1", bucket="test-only-foody")
    event = {"event_id": str(uuid4()), "payload": {"status": "DELIVERED"}}
    first = publish_immutable(client, config, event)
    assert first == publish_immutable(client, config, event)
    with pytest.raises(ValueError, match="mismatch"):
        publish_immutable(client, config, {**event, "payload": {"status": "CANCELLED"}})


@pytest.mark.skipif(
    not os.getenv("FOODY_TEST_DATABASE_URL"),
    reason="requires explicit rollback-only PostgreSQL DSN",
)
def test_transactional_event_capture_and_publish_rollback(monkeypatch):
    from pathlib import Path

    import psycopg

    from src.ordering.event_export import export_pending
    from src.ordering.service import change_status, create_order, submit_review

    class S3:
        def put_object(self, **kwargs):
            pass

    with psycopg.connect(os.environ["FOODY_TEST_DATABASE_URL"]) as conn:
        try:
            conn.execute(Path("sql/postgres/migrations/008_online_event_outbox.sql").read_text())
            baseline = conn.execute("SELECT count(*) FROM online_event_outbox").fetchone()[0]
            order = create_order(conn, "145", [{"variant_id": "145-04-06-v1", "quantity": 1}])
            for _ in range(3):
                change_status(conn, order["order_id"])

            def predict(text):
                return {
                    "aspects": [{"label": "FOOD#QUALITY", "sentiment": "positive", "score": 0.9}],
                    "metadata": {"version": "test-only"},
                }

            submit_review(conn, order["order_id"], 5, "Rollback-only test", predict=predict)
            conn.execute("SET CONSTRAINTS foody_review_outbox IMMEDIATE")
            rows = conn.execute(
                "SELECT event_type,payload FROM online_event_outbox WHERE event_sequence > 0 ORDER BY event_sequence"
            ).fetchall()[baseline:]
            assert [r[0] for r in rows] == [
                "ORDER_CREATED",
                "STATUS_CHANGED",
                "STATUS_CHANGED",
                "ORDER_DELIVERED",
                "REVIEW_SUBMITTED",
            ]
            assert len(rows[0][1]["items"]) == 1
            assert len(rows[-1][1]["aspects"]) == 1
            with conn.transaction():
                conn.execute(
                    "INSERT INTO online_event_outbox(event_type,entity_id,restaurant_id,event_timestamp,payload) VALUES('ORDER_CREATED','failed','145',now(),'{}')"
                )
            monkeypatch.setenv("FOODY_LIVE_EVENT_SYNC_ENABLED", "true")
            result = export_pending(
                conn,
                config=CloudConfig(region="ap-southeast-1", bucket="test-only-foody"),
                client=S3(),
            )
            assert result["published"] >= 5 and result["failed"] == 0
            assert (
                export_pending(
                    conn,
                    config=CloudConfig(region="ap-southeast-1", bucket="test-only-foody"),
                    client=S3(),
                )["published"]
                == 0
            )
        finally:
            conn.rollback()
