"""Capability cancellation / transactional race and truthful health contracts."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_ordering_web_fix import isolated_db as shared_db

from src.monitoring.system_status import aggregate, airflow_snapshot
from src.ordering.customer_cancel import Cancellation, cancel
from src.ordering.public_reviews import tracking_secret
from src.ordering.service import change_status, create_order


@pytest.fixture
def db(monkeypatch):
    from src.security import public_ordering

    # Each API scenario has its own rate-limit window; earlier test requests
    # must not replace the ownership rejection under test with a global 429.
    monkeypatch.setattr(public_ordering, "write_limit", public_ordering.WindowLimit(10))
    connect = shared_db.__wrapped__(monkeypatch)
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    monkeypatch.setenv("FOODY_PUBLIC_TRACKING_KEY", "isolated-tracking-" + "x" * 40)
    return connect


def order(connect, state="PENDING", public=True):
    from src.ordering.menu import list_menu

    with connect() as conn:
        variant = list_menu(conn, "145")[0]["variants"][0]["variant_id"]
        oid = create_order(
            conn,
            "145",
            [{"variant_id": variant, "quantity": 1}],
            idempotency_key=uuid4().hex,
            public_demo=public,
        )["order_id"]
        for _ in range({"PENDING": 0, "PREPARING": 1, "DELIVERING": 2, "DELIVERED": 3}[state]):
            change_status(conn, oid)
    return oid


@pytest.mark.parametrize("state", ["PENDING", "PREPARING"])
def test_cancel_atomic_idempotent_and_revenue(db, state):
    oid = order(db, state)
    body = Cancellation(expected_status=state, reason="Đổi kế hoạch")
    with db() as conn:
        # This optional additive migration is ONLY applied to this disposable DB.
        conn.execute(
            "ALTER TABLE order_status_history ADD COLUMN IF NOT EXISTS cancellation_reason TEXT"
        )

    def submit(_):
        with db() as conn:
            return cancel(conn, oid, tracking_secret(oid), body)

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(submit, range(3)))
    assert sum(not r["idempotent_replay"] for r in results) == 1
    with db() as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM online_event_outbox WHERE entity_id=%s AND event_type='ORDER_CANCELLED'",
                (oid,),
            ).fetchone()[0]
            == 1
        )
        assert conn.execute(
            "SELECT new_status,cancellation_reason FROM order_status_history WHERE order_id=%s ORDER BY status_event_id DESC LIMIT 1",
            (oid,),
        ).fetchone() == ("CANCELLED", "Đổi kế hoạch")
        status, when = conn.execute(
            "SELECT order_status,cancelled_at FROM fact_order WHERE order_id=%s", (oid,)
        ).fetchone()
        assert status == "CANCELLED" and when is not None
        assert (
            conn.execute(
                "SELECT count(*) FROM fact_order WHERE order_id=%s AND order_status='DELIVERED'",
                (oid,),
            ).fetchone()[0]
            == 0
        )


@pytest.mark.parametrize("state", ["DELIVERING", "DELIVERED"])
def test_delivery_rejects_customer_cancellation(db, state):
    oid = order(db, state)
    with pytest.raises(HTTPException) as error, db() as conn:
        cancel(conn, oid, tracking_secret(oid), Cancellation(expected_status=state))
    assert error.value.status_code == 409
    if state == "DELIVERING":
        with db() as conn:
            change_status(conn, oid, expected_status=state)


def test_ownership_and_nonpublic_order(db):
    oid = order(db)
    for supplied in (None, "wrong", tracking_secret("another-order")):
        with pytest.raises(HTTPException) as error, db() as conn:
            cancel(conn, oid, supplied, Cancellation(expected_status="PENDING"))
        assert error.value.status_code == 403
    historical = order(db, public=False)
    with pytest.raises(HTTPException) as error, db() as conn:
        cancel(
            conn, historical, tracking_secret(historical), Cancellation(expected_status="PENDING")
        )
    assert error.value.status_code == 403
    with db() as conn:
        cancel(conn, oid, tracking_secret(oid), Cancellation(expected_status="PENDING"))
        change_status(conn, historical, cancel=True)


def test_race_delivery_vs_cancel(db):
    for _ in range(4):
        oid = order(db, "PREPARING")

        def compete(action, oid=oid):
            try:
                with db() as conn:
                    if action == "cancel":
                        return cancel(
                            conn,
                            oid,
                            tracking_secret(oid),
                            Cancellation(expected_status="PREPARING"),
                        )["status"]
                    return change_status(conn, oid, expected_status="PREPARING")["status"]
            except (HTTPException, ValueError):
                return "CONFLICT"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compete, ("cancel", "advance")))
        assert results.count("CONFLICT") == 1
        with db() as conn:
            states = [
                r[0]
                for r in conn.execute(
                    "SELECT new_status FROM order_status_history WHERE order_id=%s", (oid,)
                ).fetchall()
            ]
            assert not ({"CANCELLED", "DELIVERING"} <= set(states))
            if "DELIVERING" in states:
                change_status(conn, oid, expected_status="DELIVERING")


def test_reason_validation():
    for value in ("x" * 301, "reason\x00"):
        with pytest.raises(ValidationError):
            Cancellation(expected_status="PENDING", reason=value)


def test_api_capability_and_stale_status(db):
    from fastapi.testclient import TestClient

    from app.api import api

    oid = order(db, "PREPARING")
    client = TestClient(api)
    url = f"/ordering/orders/{oid}/customer-cancel"
    body = {"expected_status": "PREPARING"}
    assert client.post(url, json=body).status_code == 403
    assert client.post(url, json=body, headers={"X-Foody-Order-Secret": "wrong"}).status_code == 403
    headers = {"X-Foody-Order-Secret": tracking_secret(oid)}
    assert client.post(url, json={"expected_status": "PENDING"}, headers=headers).status_code == 409
    assert client.post(url, json={**body, "reason": "x" * 301}, headers=headers).status_code == 422
    first = client.post(url, json=body, headers=headers)
    again = client.post(url, json=body, headers=headers)
    assert first.status_code == again.status_code == 200
    assert first.json()["status"] == "CANCELLED"
    assert again.json()["idempotent_replay"] is True


def test_tracking_ui_confirmation_keeps_order(monkeypatch):
    from streamlit.testing.v1 import AppTest

    from app import ordering as web

    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    monkeypatch.setattr(
        web, "api_call", lambda *a, **kw: {"status": "PREPARING", "total_amount": 20000}
    )

    def display():
        import streamlit as st

        from app.ordering import _track_order

        st.session_state["ordering_order_secrets"] = {"fixture": "private-fixture"}
        _track_order("fixture")

    app = AppTest.from_function(display, default_timeout=20).run()
    assert not app.exception
    # Header spelling/state-key verified against the actual existing UI helper.
    buttons = [b for b in app.button if b.label == "Hủy đơn hàng"]
    assert len(buttons) == 1
    buttons[0].click().run()
    assert any(b.label == "Xác nhận hủy đơn" for b in app.button)
    app.button(key="keep_customer_order").click().run()
    assert not app.exception


def test_paused_metadata_is_readonly(tmp_path):
    path = tmp_path / "airflow.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(
            "CREATE TABLE dag(dag_id TEXT,is_paused INTEGER,is_active INTEGER);CREATE TABLE job(job_type TEXT,state TEXT,latest_heartbeat TEXT);"
        )
        conn.execute("INSERT INTO dag VALUES ('foody_cloud_incremental',1,1)")
        conn.execute(
            "INSERT INTO job VALUES ('SchedulerJob','running',?)", ("2026-11-29 14:00:00",)
        )
    original = path.read_bytes()
    result = airflow_snapshot(path, datetime(2026, 11, 29, 14, 0, 5, tzinfo=UTC))
    assert result == {"state": "PAUSED", "paused": True, "heartbeat_age_seconds": 5}
    assert original == path.read_bytes()
    assert airflow_snapshot(tmp_path / "missing.db")["state"] == "UNKNOWN"
    assert not (tmp_path / "missing.db").exists()


def test_health_never_hides_backlog_or_unknowns():
    services = dict.fromkeys(("backend", "postgres", "ordering-web"), "HEALTHY")
    cloud = {
        "status": "HEALTHY",
        "last_success_utc": "2026-11-29T14:00:00Z",
        "raw_loaded_at": "2026-11-29T13:59:00Z",
    }
    airflow = {"state": "RUNNING", "paused": False, "heartbeat_age_seconds": 1}
    assert aggregate(services, {"pending": 0}, cloud, airflow)["status"] == "HEALTHY"
    paused = {**airflow, "state": "PAUSED", "paused": True}
    result = aggregate(services, {"pending": 5}, cloud, paused)
    assert result["status"] == "DEGRADED" and "tạm dừng" in result["primary_reason"]
    assert aggregate(services, {"pending": None}, cloud, airflow)["status"] == "DEGRADED"
    assert (
        aggregate({**services, "postgres": "DOWN"}, {"pending": 0}, cloud, airflow)["status"]
        == "DOWN"
    )
    assert (
        aggregate(services, {"pending": 0}, {"status": "DEGRADED"}, airflow)["data_freshness"]
        == "UNKNOWN"
    )


def test_scheduler_only_probe_does_not_require_webserver(monkeypatch):
    import src.monitoring.system_status as status
    from src.monitoring.operations import health_summary

    monkeypatch.setenv("FOODY_AIRFLOW_MONITOR_ENABLED", "true")
    monkeypatch.setenv("FOODY_AIRFLOW_SCHEDULER_ONLY", "true")
    monkeypatch.delenv("FOODY_DATABASE_URL", raising=False)
    monkeypatch.setattr(status, "airflow_snapshot", lambda: {"heartbeat_age_seconds": 2})
    assert health_summary(probe=lambda url: False)["airflow"] == "HEALTHY"
    monkeypatch.setattr(status, "airflow_snapshot", lambda: {"heartbeat_age_seconds": None})
    assert health_summary(probe=lambda url: True)["airflow"] == "UNKNOWN"
    monkeypatch.setattr(status, "airflow_snapshot", lambda: {"heartbeat_age_seconds": 500})
    assert health_summary(probe=lambda url: True)["airflow"] == "DOWN"
