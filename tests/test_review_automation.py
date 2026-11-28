"""Scoped scheduled review acceptance; cloud clients are fixtures only."""

from contextlib import contextmanager

import pytest

from src.ordering import review_automation as auto


class Selection:
    def __init__(self, rows):
        self.rows = rows
        self.sql = []

    def execute(self, sql, args=()):
        self.sql.append((sql, args))
        return self

    def fetchall(self):
        return self.rows


def test_selector_requires_canonical_feedback_delivered_and_matching_outbox():
    conn = Selection([])
    assert auto.eligible_events(conn) == []
    sql = conn.sql[0][0]
    for guard in ("public_ordering_review", "REVIEW_SUBMITTED", "DELIVERED", "foody_public_ordering_v1", "source_row_sha256", "SYNCED"):
        assert guard in sql
    with pytest.raises(ValueError):
        auto.eligible_events(conn, ["not-an-eligible-event"])


def test_idle_never_calls_cloud(monkeypatch):
    @contextmanager
    def connect():
        yield Selection([])

    monkeypatch.setattr(auto, "connection", connect)
    from src.ordering import event_export
    monkeypatch.setattr(event_export, "export_pending", lambda *a, **k: pytest.fail("No unrelated export"))
    assert auto.publish_reviews()["event_ids"] == []
    assert auto.ingest_reviews([])["s3_events"] == 0


def test_failed_publication_commits_attempts_before_airflow_retry(monkeypatch):
    committed = []

    @contextmanager
    def connect():
        yield Selection([("selected",)])
        committed.append(True)

    monkeypatch.setattr(auto, "connection", connect)
    from src.ordering import event_export

    def failed(conn, **kwargs):
        assert kwargs["event_ids"] == ["selected"]
        return {"status": "FAILED"}

    monkeypatch.setattr(event_export, "export_pending", failed)
    with pytest.raises(RuntimeError):
        auto.publish_reviews()
    assert committed == [True]


def test_invalid_selection_fails_before_cloud(monkeypatch):
    monkeypatch.setattr(auto, "connection", lambda: pytest.fail("Invalid selection"))
    with pytest.raises(ValueError):
        auto.ingest_reviews(["same", "same"])


@pytest.mark.parametrize("raw_rows,staged,audited", [([], 1, 1), ([("1803", 1, "changed", "hash")], 1, 1), ([("1803", 5, "fixture", "hash")], 0, 1), ([("1803", 5, "fixture", "hash")], 1, 0)])
def test_missing_raw_staging_or_audit_never_acknowledges(monkeypatch, raw_rows, staged, audited):
    from src import cloud_incremental as cloud
    from src.ordering import snowflake_sync

    class Pg(Selection):
        def fetchone(self):
            return (1,)

    @contextmanager
    def connect():
        yield Pg([("eid", "rid", "1803", 5, "fixture", "hash")])

    class Cursor:
        def execute(self, sql, args):
            self.sql = sql

        def fetchall(self):
            return raw_rows

        def fetchone(self):
            return (staged if 'STAGING' in self.sql else audited,)

    class Snowflake:
        def cursor(self):
            return Cursor()

        def close(self):
            pass

    monkeypatch.setattr(auto, "connection", connect)
    monkeypatch.setattr(cloud, "load_incremental_events", lambda **kwargs: {"status": "SUCCESS"})
    monkeypatch.setattr(cloud, "snowflake_connection", Snowflake)
    monkeypatch.setattr(snowflake_sync, "_record", lambda *args: pytest.fail("Unverified review must not be acknowledged"))
    with pytest.raises(ValueError):
        auto.ingest_reviews(["eid"])
