"""Ordering regressions. PostgreSQL tests require an explicit disposable local DSN."""

import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from app import api as backend
from app import ordering as web
from src.ordering.service import change_status, create_order


def test_customer_validation_and_vietnam_display():
    assert web._validate_customer("An", "0901234567", "Demo address") is None
    assert web._validate_customer("An", "+84 901 234 567", "Demo address") is None
    assert web._validate_customer("A", "0901234567", "Demo address")
    assert web._validate_customer("An", "invalid", "Demo address")
    assert web.money(123000) == "123.000 ₫"
    assert "chưa xác định múi giờ" in web.local_time("2026-11-26T01:00:00")
    assert web.local_time("2026-11-26T01:00:00Z") == "26/11/2026 08:00"
    assert web.local_time("2026-11-26T08:00:00+07:00") == "26/11/2026 08:00"


def test_operator_fails_closed_before_database(monkeypatch):
    monkeypatch.setenv("FOODY_ORDERING_OPERATOR_TOKEN", "a" * 32)
    client = TestClient(backend.api)
    assert client.get("/ordering/orders").status_code == 403
    assert client.post("/ordering/orders/demo/advance").status_code == 403
    assert client.post("/ordering/orders/demo/cancel").status_code == 403
    assert (
        client.get(
            "/ordering/operator", headers={"Authorization": "Bearer " + "a" * 32}
        ).status_code
        == 200
    )
    monkeypatch.delenv("FOODY_ORDERING_OPERATOR_TOKEN")
    assert client.get("/ordering/operator").status_code == 503


def test_scheduled_sync_never_writes_legacy_status(monkeypatch):
    from src.ordering.snowflake_sync import sync_entity

    class NoWrites:
        def execute(self, *args):
            pytest.fail("Scheduled sync must use committed outbox, not legacy status enum")

    monkeypatch.setenv("FOODY_LIVE_EVENT_SYNC_ENABLED", "true")
    assert sync_entity(NoWrites(), "order", "test")["snowflake"] == "OUTBOX_PENDING"


def test_streamlit_cart_retry_and_control_navigation(monkeypatch):
    """Real Streamlit widget/rerun interactions with a deterministic API double."""
    from fastapi import HTTPException

    posts = []
    fail = [True]

    def request(method, url, **kw):
        from types import SimpleNamespace

        path = url.split(web.BASE)[-1]
        if path == "/ordering/restaurants":
            body = [{"restaurant_id": "145", "restaurant_name": "Demo Cafe"}]
        elif path.endswith("/menu"):
            body = [
                {
                    "menu_item_id": "test-item",
                    "item_name": "Test product",
                    "category": "Demo",
                    "is_available": True,
                    "variants": [
                        {
                            "variant_id": "test-v",
                            "variant_name": "Tall",
                            "unit_price": 65000,
                            "variant_available": True,
                        }
                    ],
                }
            ]
        elif path == "/ordering/orders" and method == "POST":
            posts.append(kw)
            if fail[0]:
                import requests

                raise requests.Timeout("isolated timeout after commit")
            body = {
                "order_id": "ISOLATED-ORDER",
                "source": "live_web",
                "status": "PENDING",
                "total_amount": 65000,
            }
        elif path == "/ordering/orders/ISOLATED-ORDER":
            body = {
                "order_id": "ISOLATED-ORDER",
                "status": "PENDING",
                "total_amount": 65000,
                "created_at": "2026-11-26T01:00:00Z",
            }
        elif path == "/ordering/operator":
            raise HTTPException(403)
        else:
            raise AssertionError((method, path))
        return SimpleNamespace(status_code=200, json=lambda: body)

    monkeypatch.setattr(web.requests, "request", request)
    at = AppTest.from_file(Path(web.__file__).resolve(), default_timeout=20).run()
    assert not at.exception
    at.button(key="choose_145").click().run()
    at.button(key="add_test-v").click().run()
    assert at.session_state["ordering_cart"]["test-v"]["quantity"] == 1
    at.button(key="plus_test-v").click().run()
    assert at.session_state["ordering_cart"]["test-v"]["quantity"] == 2
    at.button(key="minus_test-v").click().run()
    at.button(key="FormSubmitter:checkout-Đặt đơn").click().run()
    assert at.warning and not posts
    at.text_input[1].set_value("Test User")
    at.text_input[2].set_value("0901234567")
    at.text_area[0].set_value("Demo address")
    at.button(key="FormSubmitter:checkout-Đặt đơn").click().run()
    assert at.error and at.session_state["ordering_cart"]
    key = posts[0]["headers"]["Idempotency-Key"]
    fail[0] = False
    at.button(key="retry_order").click().run()
    assert not at.exception
    assert posts[1]["headers"]["Idempotency-Key"] == key
    assert at.session_state["ordering_cart"] == {}
    assert any("Đơn hàng đã được ghi nhận thành công." == x.value for x in at.success)
    assert any('FD-' in x.value for x in at.caption)
    at.radio[0].set_value("Order Control").run()
    assert any(x.label == "Mã truy cập người vận hành" for x in at.text_input)


@pytest.fixture
def isolated_db(monkeypatch):
    dsn = os.getenv("FOODY_ORDERING_TEST_DSN")
    if not dsn:
        pytest.skip("Requires explicitly isolated tmpfs PostgreSQL; never accepted data")
    import psycopg
    from psycopg.conninfo import conninfo_to_dict

    info = conninfo_to_dict(dsn)
    assert info["host"] == "127.0.0.1" and info["dbname"] == "foody_ordering_fix_test"
    monkeypatch.setenv("FOODY_DATABASE_URL", dsn)
    monkeypatch.setenv("FOODY_LIVE_EVENT_SYNC_ENABLED", "true")
    monkeypatch.setenv("FOODY_ORDERING_OPERATOR_TOKEN", "isolated_operator_" + "x" * 32)

    @contextmanager
    def connect():
        with psycopg.connect(dsn) as conn:
            yield conn

    return connect


def test_real_postgres_concurrent_idempotency_and_outbox(isolated_db):
    from src.ordering.menu import list_menu

    with isolated_db() as conn:
        variant = list_menu(conn, "145")[0]["variants"][0]["variant_id"]
    key = uuid4().hex
    lines = [{"variant_id": variant, "quantity": 2}]

    def submit(_):
        with isolated_db() as conn:
            return create_order(conn, "145", lines, idempotency_key=key)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(submit, range(4)))
    oid = results[0]["order_id"]
    assert len({x["order_id"] for x in results}) == 1
    assert sum(not x.get("idempotent_replay") for x in results) == 1
    with isolated_db() as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM online_event_outbox WHERE entity_id=%s", (oid,)
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "SELECT count(*) FROM fact_order_item WHERE order_id=%s", (oid,)
            ).fetchone()[0]
            == 1
        )
        with pytest.raises(ValueError, match="another order"):
            create_order(conn, "145", [{"variant_id": variant, "quantity": 1}], idempotency_key=key)
        assert change_status(conn, oid, expected_status="PENDING")["status"] == "PREPARING"
        with pytest.raises(ValueError, match="refresh"):
            change_status(conn, oid, expected_status="PENDING")
        assert change_status(conn, oid, expected_status="PREPARING")["status"] == "DELIVERING"
        assert change_status(conn, oid, expected_status="DELIVERING")["status"] == "DELIVERED"
        with pytest.raises(ValueError):
            change_status(conn, oid, cancel=True)
        assert (
            conn.execute(
                "SELECT count(*) FROM online_event_outbox WHERE entity_id=%s", (oid,)
            ).fetchone()[0]
            == 4
        )


def test_real_api_commit_survives_postcommit_failure(isolated_db, monkeypatch):
    import src.ordering.snowflake_sync as sync
    from src.ordering.menu import list_menu

    with isolated_db() as conn:
        variant = list_menu(conn, "145")[0]["variants"][0]["variant_id"]

    def broken(*args):
        raise RuntimeError("isolated legacy bookkeeping failure")

    monkeypatch.setattr(sync, "sync_entity", broken)
    monkeypatch.setattr(backend, "security_event", lambda *a: None)
    client = TestClient(backend.api)
    key = uuid4().hex
    payload = {"restaurant_id": "145", "lines": [{"variant_id": variant, "quantity": 1}]}
    a = client.post("/ordering/orders", json=payload, headers={"Idempotency-Key": key})
    b = client.post("/ordering/orders", json=payload, headers={"Idempotency-Key": key})
    assert a.status_code == b.status_code == 201
    assert a.json()["order_id"] == b.json()["order_id"]
    assert a.json()["sync"] == {"local_db": "SAVED", "snowflake": "DEFERRED"}
    headers = {"Authorization": "Bearer " + os.environ["FOODY_ORDERING_OPERATOR_TOKEN"]}
    assert client.get("/ordering/orders", headers=headers).status_code == 200
    oid = a.json()["order_id"]
    assert (
        client.post(
            f"/ordering/orders/{oid}/cancel?expected_status=PENDING", headers=headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/ordering/orders/{oid}/advance?expected_status=PENDING", headers=headers
        ).status_code
        == 400
    )


def test_public_progression_is_scoped_atomic_and_restart_safe(isolated_db):
    from datetime import timedelta

    from src.ordering.demo_progression import DATASET, run_once
    from src.ordering.menu import list_menu

    with isolated_db() as conn:
        variant = list_menu(conn, "145")[0]["variants"][0]["variant_id"]
        now = conn.execute("SELECT CURRENT_TIMESTAMP").fetchone()[0] - timedelta(seconds=50)
        lines = [{"variant_id": variant, "quantity": 1}]
        key = uuid4().hex
        marked = create_order(conn, "145", lines, now=now, idempotency_key=key, public_demo=True)
        old = create_order(conn, "145", lines, now=now, idempotency_key=uuid4().hex)
        cancelled = create_order(conn, "145", lines, now=now, idempotency_key=uuid4().hex, public_demo=True)
        change_status(conn, cancelled["order_id"], cancel=True)
        # A retry after switching on public mode must not enroll an old order.
        old_key = uuid4().hex
        replay_old = create_order(conn, "145", lines, now=now, idempotency_key=old_key)
        assert create_order(conn, "145", lines, idempotency_key=old_key, public_demo=True)["idempotent_replay"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(lambda _: run_once(isolated_db), range(4))) == 3
    assert run_once(isolated_db) == 0
    with isolated_db() as conn:
        rows = dict(conn.execute("SELECT order_id,order_status FROM fact_order WHERE order_id=ANY(%s)",
                                ([marked["order_id"], old["order_id"], cancelled["order_id"], replay_old["order_id"]],)))
        assert rows[marked["order_id"]] == "DELIVERED"
        assert rows[old["order_id"]] == rows[replay_old["order_id"]] == "PENDING"
        assert rows[cancelled["order_id"]] == "CANCELLED"
        assert conn.execute("SELECT source_dataset FROM fact_order WHERE order_id=%s", (marked["order_id"],)).fetchone()[0] == DATASET
        for table in ("order_status_history", "online_event_outbox"):
            column = "order_id" if table == "order_status_history" else "entity_id"
            assert conn.execute(f"SELECT count(*) FROM {table} WHERE {column}=%s", (marked["order_id"],)).fetchone()[0] == 4
        assert create_order(conn, "145", lines, idempotency_key=key, public_demo=True)["idempotent_replay"]


def test_public_review_api_isolated_storage_and_no_pipeline(isolated_db, monkeypatch, tmp_path):
    from src.ordering.menu import list_menu

    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_CODE", "isolated-public-code-not-secret")
    monkeypatch.setenv("FOODY_PUBLIC_TRACKING_KEY", "isolated-tracking-key-" + "x" * 32)
    monkeypatch.setenv("FOODY_PUBLIC_REVIEW_DB", str(tmp_path / "demo_reviews.sqlite3"))
    with isolated_db() as conn:
        variant = list_menu(conn, "145")[0]["variants"][0]["variant_id"]
    client = TestClient(backend.api)
    key = uuid4().hex
    order = client.post("/ordering/orders", json={"restaurant_id": "145", "lines": [{"variant_id": variant, "quantity": 1}]},
                        headers={"Idempotency-Key": key, "X-Foody-Demo-Code": "isolated-public-code-not-secret"})
    assert order.status_code == 201
    result = order.json()
    oid = result["order_id"]
    proof = {"X-Foody-Order-Secret": result["tracking_secret"]}
    body = {"rating": 5, "aspects": {"food": 4, "service": 5, "price": 3, "packaging": 5}, "comment": "Tốt"}
    url = f"/ordering/orders/{oid}/public-review"
    assert client.post(url, json=body).status_code == 403
    assert client.post(url, json=body, headers={"X-Foody-Order-Secret": "isolated-public-code-not-secret"}).status_code == 403
    assert client.post(url, json=body, headers=proof).status_code == 409
    with isolated_db() as conn:
        for _ in range(3):
            change_status(conn, oid)
        before = tuple(conn.execute("SELECT (SELECT count(*) FROM fact_review_v2),(SELECT count(*) FROM fact_review_aspect),(SELECT count(*) FROM online_event_outbox)").fetchone())
    assert client.post(url, content=b"x" * 8193, headers=proof).status_code == 413
    first = client.post(url, json=body, headers=proof)
    assert first.status_code == 200 and first.json()["stored"]
    assert first.headers["cache-control"] == "no-store"
    again = client.post(url, json=body, headers=proof)
    assert again.status_code == 200 and again.json()["idempotent_replay"]
    assert client.post(url, json={"rating": 1}, headers=proof).status_code == 409
    assert client.get(url, headers=proof).json()["review"]["rating"] == 5
    assert client.post(f"/ordering/orders/{oid}/review", json={"rating": 5, "comment": "legacy"}).status_code == 403
    with isolated_db() as conn:
        assert tuple(conn.execute("SELECT (SELECT count(*) FROM fact_review_v2),(SELECT count(*) FROM fact_review_aspect),(SELECT count(*) FROM online_event_outbox)").fetchone()) == before
