"""55 named defense regressions; all mutations use mocks/tmpfs PostgreSQL only."""

from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_ordering_web_fix import isolated_db as shared_db
from test_public_review_sync import FakeS3, delivered

from src import cloud_incremental as cloud
from src.cloud_foundation import CloudConfig
from src.ordering import public_review_sync as sync
from src.ordering import review_analysis as inference
from src.ordering.event_export import export_pending
from src.ordering.public_reviews import DemoReview, owned_delivered, tracking_secret
from src.security.public_ordering import require_invitation
from src.ui.recent_reviews import merge_reviews


@pytest.fixture
def isolated_db(monkeypatch):
    return shared_db.__wrapped__(monkeypatch)


@pytest.fixture
def cart_app(monkeypatch):
    from streamlit.testing.v1 import AppTest

    from app import ordering as web
    from src.ui.teammate_ordering import lamp

    monkeypatch.setattr(lamp, "theme_lamp", lambda **kw: None)
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")

    def request(method, url, **kwargs):
        assert method == "GET", "Cart regression must never submit an order"
        if url.endswith("/restaurants"):
            body = [{"restaurant_id": "1803", "restaurant_name": "AZ Tea"}]
        else:
            body = [
                {
                    "menu_item_id": key,
                    "item_name": name,
                    "category": "Drinks",
                    "is_available": True,
                    "variants": [
                        {
                            "variant_id": key,
                            "variant_name": "L",
                            "unit_price": price,
                            "variant_available": True,
                        }
                    ],
                }
                for key, name, price in [("tea", "Trà đào", 22000), ("milk", "Trà sữa", 35000)]
            ]
        return SimpleNamespace(status_code=200, json=lambda: body)

    monkeypatch.setattr(web.requests, "request", request)
    app = AppTest.from_file(Path(web.__file__).resolve(), default_timeout=20).run()
    app.button(key="choose_1803").click().run()
    assert not app.exception
    return app


@pytest.mark.parametrize("case", [f"A{i:02}" for i in range(1, 11)])
def test_A_cart(case, cart_app):
    app = cart_app
    if case == "A08":
        assert not app.session_state["ordering_cart"]
        assert not any(b.label == "Đặt đơn" for b in app.button)
        return
    app.button(key="add_tea").click().run()
    if case == "A01":
        assert app.session_state["ordering_cart"]["tea"]["quantity"] == 1
    elif case in {"A02", "A03", "A06"}:
        app.button(key="plus_tea").click().run()
        if case == "A02":
            assert app.session_state["ordering_cart"]["tea"]["quantity"] == 2
        elif case == "A03":
            app.button(key="minus_tea").click().run()
            assert app.session_state["ordering_cart"]["tea"]["quantity"] == 1
        else:
            assert any(m.value == "44.000 ₫" for m in app.metric)
    elif case == "A04":
        app.button(key="remove_tea").click().run()
        assert app.session_state["ordering_cart"] == {}
    elif case == "A05":
        app.button(key="add_milk").click().run()
        assert len(app.session_state["ordering_cart"]) == 2
        assert any(m.value == "57.000 ₫" for m in app.metric)
    elif case == "A07":
        from app.ordering import money

        assert money(Decimal("1234567")) == "1.234.567 ₫"
    elif case == "A09":
        app.run()
        assert app.session_state["ordering_cart"]["tea"]["quantity"] == 1
    else:
        assert any('data-q="1"' in m.value for m in app.markdown)
        app.session_state["ordering_dark"] = True
        app.run()
        assert app.session_state["ordering_dark"]
        assert any('data-q="1"' in m.value for m in app.markdown)
        assert not app.exception


def sample_review(rid="real", **kw):
    return {
        "review_id": rid,
        "review_text": "Ngon",
        "created_at": datetime(2026, 11, 28, 0, tzinfo=UTC),
        "rating": None,
        **kw,
    }


@pytest.mark.parametrize("case", [f"B{i:02}" for i in range(1, 11)])
def test_B_reviews(case, monkeypatch, tmp_path):
    if case == "B01":
        assert DemoReview(comment="Món ăn ngon").rating is None
    elif case == "B02":
        assert merge_reviews([sample_review(rating=8)], [])[0]["rating_scale"] == 10
    elif case == "B03":
        assert merge_reviews([], [sample_review(customer_aspect_ratings={})])[0]["rating"] is None
    elif case == "B04":
        assert (
            merge_reviews([], [sample_review(restaurant_id="1803")])[0]["restaurant_id"] == "1803"
        )
    elif case == "B05":
        assert len(merge_reviews([sample_review("old")], [sample_review("live")])) == 2
    elif case == "B06":
        rows = merge_reviews(
            [sample_review("old", created_at=datetime(2026, 11, 27, tzinfo=UTC))],
            [sample_review("new")],
        )
        assert rows[0]["review_id"] == "new"
        assert rows[0]["display_time"] == "28/11/2026 07:00"
    elif case == "B07":
        rows = merge_reviews(
            [sample_review("same")], [sample_review("same", review_text="Original live comment")]
        )
        assert len(rows) == 1
        assert rows[0]["review_text"] == "Original live comment"
    elif case == "B08":
        monkeypatch.setattr("src.ui.recent_reviews.test_review_ids", lambda: {"test"})
        assert merge_reviews([], [sample_review("test")]) == []
        assert merge_reviews([], [sample_review("test")], include_tests=True)[0]["is_test"]
    elif case == "B09":
        monkeypatch.setattr(inference, "CACHE", tmp_path / "cache.sqlite3")
        monkeypatch.setattr(inference, "model_hash", lambda: "accepted-fixture")

        def predict(text):
            assert inference.read_analysis("real")["status"] == "PENDING"
            return {"aspects": [{"label": "FOOD#QUALITY", "sentiment": "positive", "score": 0.9}]}

        assert inference.analyze_one("real", "Ngon", predictor=predict)
        assert inference.read_analysis("real")["status"] == "SUCCESS"
        assert not inference.analyze_one(
            "real", "Ngon", predictor=lambda _: pytest.fail("Cached prediction reran")
        )
        inference.analyze_one(
            "failed", "Ngon", predictor=lambda _: (_ for _ in ()).throw(RuntimeError())
        )
        assert inference.read_analysis("failed")["status"] == "FAILED"
    else:
        old = [sample_review("old")]
        live = [sample_review("live", created_at=datetime(2026, 11, 28, 0, 1, tzinfo=UTC))]
        assert merge_reviews(old, live) == merge_reviews(old, live)
        assert [
            r["review_id"]
            for r in merge_reviews(
                old,
                live + [sample_review("new", created_at=datetime(2026, 11, 28, 0, 2, tzinfo=UTC))],
            )
        ] == ["new", "live", "old"]


@pytest.fixture
def sales_fixture():
    import os

    import psycopg

    dsn = os.getenv("FOODY_ORDERING_TEST_DSN")
    if not dsn:
        pytest.skip("Requires explicitly isolated tmpfs PostgreSQL")
    from psycopg.conninfo import conninfo_to_dict

    info = conninfo_to_dict(dsn)
    assert info["host"] == "127.0.0.1" and info["dbname"] == "foody_ordering_fix_test"
    assert info.get("port") in {"55439", "18543"}
    conn = psycopg.connect(dsn)
    # Source-owned fixture rows; rolled back as one isolated transaction.
    conn.execute("DELETE FROM fact_order WHERE order_id LIKE 'REG55-%'")
    for i, (rid, amount, status, day) in enumerate(
        [
            ("1803", 10000, "DELIVERED", 20),
            ("1803", 22000, "DELIVERED", 27),
            ("1803", 99000, "CANCELLED", 28),
            ("2642", 49000, "DELIVERED", 26),
            ("145", 35000, "PENDING", 28),
            ("1803", 12000, "DELIVERED", 28),
        ]
    ):
        conn.execute(
            "INSERT INTO dim_date(date_key,calendar_date,day,month,year) VALUES (%s,%s,%s,11,2026) ON CONFLICT DO NOTHING",
            (20261100 + day, date(2026, 11, day), day),
        )
        conn.execute(
            "INSERT INTO fact_order(order_id,restaurant_id,date_key,sales_amount,total_amount,order_status,source,created_at,delivered_at) VALUES (%s,%s,%s,%s,%s,%s,'historical',%s,%s)",
            (
                "REG55-" + str(i),
                rid,
                20261100 + day,
                amount,
                amount,
                status,
                datetime(2026, 11, day, 12, i, tzinfo=UTC),
                datetime(2026, 11, day, 13, i, tzinfo=UTC) if status == "DELIVERED" else None,
            ),
        )
    yield conn
    conn.rollback()
    conn.close()


C_CASES = [
    ("C01", "đơn gần đây nhất giá bao nhiêu", "latest_order", None, None),
    ("C02", "đơn vừa đặt giá bao nhiêu", "latest_order", None, None),
    ("C03", "đơn mới nhất của AZ Tea bao nhiêu tiền", "latest_order", "1803", None),
    ("C04", "đơn giao thành công gần nhất bao nhiêu", "latest_delivered_order", None, None),
    ("C05", "đơn gần nhất đang ở trạng thái nào", "latest_order", None, None),
    ("C06", "tháng 11 có bao nhiêu đơn", "order_count", "1803", 11),
    ("C07", "doanh thu AZ Tea tháng 11", "delivered_revenue", "1803", 11),
    ("C08", "doanh thu hôm nay", "delivered_revenue", "1803", 28),
    ("C09", "giá trị trung bình một đơn", "average_order_value", "1803", None),
    ("C10", "có bao nhiêu đơn bị hủy", "cancelled_orders", "1803", None),
    ("C11", "đơn mới nhất của Chicken Plus", "latest_order", "2642", None),
    ("C12", "đơn mới nhất của Starbucks", "latest_order", "145", None),
    ("C13", "đơn trong khoảng ngày 20 đến 28/11", "order_list", "1803", 11),
    ("C14", "giá bao nhiêu", "clarification", "1803", None),
    ("C15", "đơn mới nhất của Starbucks tháng 11 năm 2030", "latest_order", "145", 2030),
]


@pytest.mark.parametrize("case,question,metric,rid,period", C_CASES, ids=[r[0] for r in C_CASES])
def test_C_verified_sales(case, question, metric, rid, period, sales_fixture, monkeypatch):
    from src.sales import cross_repository
    from src.sales.order_questions import answer, classify

    conn = sales_fixture

    # Restrict the subject under test and independent oracle to fixture records.
    class FixtureConnection:
        def execute(self, sql, args=()):
            if "FROM fact_order o JOIN" in sql:
                sql = (
                    sql.replace(" WHERE ", " WHERE o.order_id LIKE 'REG55-%%' AND ", 1)
                    if " WHERE " in sql
                    else sql.replace(" ORDER BY ", " WHERE o.order_id LIKE 'REG55-%%' ORDER BY ")
                )
            return conn.execute(sql, args)

    monkeypatch.setattr(
        cross_repository,
        "catalog",
        lambda _: [
            {"restaurant_id": r, "restaurant_name": n, "is_live_demo": True}
            for r, n in [("1803", "AZ Tea"), ("2642", "Chicken Plus"), ("145", "Starbucks")]
        ],
    )
    assert classify(question) == metric
    result = answer(FixtureConnection(), question, selected_id="1803", today=date(2026, 11, 28))
    if case == "C14":
        assert result["status"] == "clarification" and not result["sql_facts"]
        return
    if case == "C15":
        assert result["status"] == "no_data"
        return
    where = "order_id LIKE 'REG55-%%'"
    params = []
    if rid:
        where += " AND restaurant_id=%s"
        params.append(rid)
    if period == 28:
        where += " AND date_key=20261128"
    elif period == 11:
        where += " AND date_key BETWEEN 20261101 AND 20261130"
    if metric.startswith("latest"):
        if metric == "latest_delivered_order":
            where += " AND order_status='DELIVERED'"
        ordering = "delivered_at" if metric == "latest_delivered_order" else "created_at"
        expected = conn.execute(
            "SELECT order_id,total_amount,order_status FROM fact_order WHERE "
            + where
            + " ORDER BY "
            + ordering
            + " DESC NULLS LAST,order_id DESC LIMIT 1",
            params,
        ).fetchone()
        row = result["sql_facts"][0]
        assert (row["order_id"], Decimal(str(row["total_amount"])), row["order_status"]) == expected
        assert "SUM(" not in result["sql_details"]["sql"]
        assert result["query_plan"]["aggregation"] == "NONE"
        assert f"{expected[1]:,.0f}".replace(",", ".") in result["answer"]
    elif metric == "order_list":
        assert (
            len(result["sql_facts"])
            == conn.execute("SELECT count(*) FROM fact_order WHERE " + where, params).fetchone()[0]
        )
    else:
        expressions = {
            "order_count": "count(*)",
            "cancelled_orders": "count(*) FILTER(WHERE order_status='CANCELLED')",
            "delivered_revenue": "sum(total_amount) FILTER(WHERE order_status='DELIVERED')",
            "average_order_value": "avg(total_amount) FILTER(WHERE order_status='DELIVERED')",
        }
        expected = conn.execute(
            "SELECT " + expressions[metric] + " FROM fact_order WHERE " + where, params
        ).fetchone()[0]
        assert float(result["sql_facts"][0]["value"]) == pytest.approx(float(expected), abs=1e-8)


@pytest.mark.parametrize("case", [f"D{i:02}" for i in range(1, 11)])
def test_D_pipeline(case, isolated_db, monkeypatch):
    from src.ordering import sales_automation

    if case in {"D01", "D02"}:
        from test_cloud_incremental_safety import event

        a, b = event(1, "PENDING"), event(2, "DELIVERED")
        orders, _ = cloud.collapse_events([b, a, a])
        assert len(orders) == 1 and orders["live-1"]["order"]["order_status"] == "DELIVERED"
        assert "s.LAST_EVENT_SEQUENCE > t.LAST_EVENT_SEQUENCE" in cloud.ORDER_MERGE_SQL
    elif case in {"D03", "D04"}:
        from src.sales.order_questions import classify

        assert classify("doanh thu hôm nay") == "delivered_revenue"
        sql = Path("dbt_foody/foody_analytics/models/marts/mart_daily_sales.sql").read_text()
        assert "upper(order_status)='DELIVERED'" in sql and "incremental_strategy='merge'" in sql
    elif case in {"D05", "D06"}:
        oid = delivered(isolated_db)
        body = DemoReview(comment="Món ăn ngon", **({"rating": 4} if case == "D05" else {}))
        with isolated_db() as c:
            one = sync.save_pg_review(c, oid, body)
            two = sync.save_pg_review(c, oid, body)
            assert one["review_id"] == two["review_id"] and two["idempotent_replay"]
            assert two["rating"] == (4 if case == "D05" else None)
    elif case == "D07":
        oid = delivered(isolated_db)
        with isolated_db() as c:
            eid = c.execute(
                "SELECT event_id FROM online_event_outbox WHERE entity_id=%s ORDER BY event_sequence LIMIT 1",
                (oid,),
            ).fetchone()[0]
        config = CloudConfig(region="ap-southeast-2", bucket="isolated-test-bucket", prefix="foody")

        class Broken:
            def put_object(self, **kwargs):
                raise RuntimeError("temporary fixture failure")

        with isolated_db() as c:
            assert export_pending(c, event_ids=[eid], client=Broken(), config=config)["failed"] == 1
        with isolated_db() as c:
            assert (
                export_pending(c, event_ids=[eid], client=FakeS3(), config=config)["published"] == 1
            )
    elif case == "D08":
        monkeypatch.setattr(
            sales_automation.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1)
        )
        monkeypatch.setattr(
            sales_automation, "connection", lambda: pytest.fail("No false sync receipt")
        )
        with pytest.raises(RuntimeError):
            sales_automation.refresh_marts({"event_ids": ["fixture"], "groups": []})
    elif case == "D09":
        assert (
            set(sales_automation.KINDS)
            == {"ORDER_CREATED", "STATUS_CHANGED", "ORDER_DELIVERED", "ORDER_CANCELLED"}
            and "REVIEW_SUBMITTED" not in sales_automation.KINDS
        )
    else:
        for f in ["mart_daily_sales.sql", "mart_monthly_sales.sql"]:
            sql = Path("dbt_foody/foody_analytics/models/marts", f).read_text()
            assert (
                "is_incremental()" in sql
                and "foody_live_sales_groups" in sql
                and "unique_key=" in sql
            )


@pytest.mark.parametrize("case", [f"E{i:02}" for i in range(1, 11)])
def test_E_failures(case, monkeypatch, tmp_path, isolated_db):
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_CODE", "test-invitation-code-123456789")
    monkeypatch.setenv("FOODY_ORDERING_OPERATOR_TOKEN", "operator-private-" + "x" * 32)
    if case in {"E01", "E02"}:
        with pytest.raises(HTTPException) as e:
            require_invitation(None if case == "E01" else "wrong", "test-key")
        assert e.value.status_code == 403
    elif case == "E03":
        from app.api import require_order_operator

        with pytest.raises(HTTPException) as e:
            require_order_operator(None)
        assert e.value.status_code == 403
    elif case == "E04":
        from src.ordering.menu import list_menu
        from src.ordering.service import create_order

        with isolated_db() as c:
            v = list_menu(c, "145")[0]["variants"][0]["variant_id"]
            key = uuid4().hex
            a = create_order(c, "145", [{"variant_id": v, "quantity": 1}], idempotency_key=key)
            b = create_order(c, "145", [{"variant_id": v, "quantity": 1}], idempotency_key=key)
            assert a["order_id"] == b["order_id"] and b["idempotent_replay"]
    elif case == "E05":
        monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
        monkeypatch.setenv("FOODY_PUBLIC_TRACKING_KEY", "fixture-key-" + "x" * 40)
        with pytest.raises(HTTPException):
            owned_delivered(
                "one", tracking_secret("two"), lambda: pytest.fail("Wrong ownership reached DB")
            )
    elif case in {"E06", "E10"}:
        from fastapi.testclient import TestClient

        from app import api

        @contextmanager
        def broken():
            raise RuntimeError("Unavailable/timeout fixture")
            yield

        monkeypatch.setattr("src.warehouse.loader.connection", broken)
        monkeypatch.setattr(api, "security_event", lambda *a, **k: None)
        r = TestClient(api.api).post(
            "/sales-ai",
            json={
                "restaurant_id": "1803",
                "question": "đơn mới nhất" if case == "E06" else "x" * 2001,
            },
        )
        assert r.status_code == (503 if case == "E06" else 422)
    elif case == "E07":
        monkeypatch.setattr(
            cloud,
            "snowflake_connection",
            lambda: pytest.fail("Recent Reviews must not depend on Snowflake"),
        )
        assert merge_reviews([sample_review()], [])[0]["review_text"] == "Ngon"
    elif case == "E08":
        monkeypatch.setattr(inference, "CACHE", tmp_path / "failed.sqlite")
        monkeypatch.setattr(inference, "model_hash", lambda: "fixture")
        inference.analyze_one(
            "r", "Ngon", predictor=lambda _: (_ for _ in ()).throw(RuntimeError())
        )
        assert inference.read_analysis("r")["status"] == "FAILED"
        oid = delivered(isolated_db)
        with isolated_db() as c:
            assert sync.save_pg_review(c, oid, DemoReview(comment="Vẫn lưu nhận xét"))["stored"]
    else:
        from src.sales.order_questions import answer

        with pytest.raises(ValueError):
            answer(None, "đơn mới nhất; DROP TABLE fact_order", today=date(2026, 11, 28))


@pytest.mark.parametrize("rating,expected", [(Decimal("8.5"), "8.5/10"), (None, None)])
def test_historical_rating_rendering(rating, expected, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(
        "src.ordering.review_analysis.read_analysis", lambda _: {"status": "PENDING"}
    )
    source = """
from decimal import Decimal
from src.ui.recent_reviews import render_reviews
render_reviews([{'review_id':'archive','review_text':'Original comment','rating':RATING,'created_at':'2026-11-28T00:00:00Z'}], [], 'AZ Tea')
""".replace("RATING", repr(rating))
    app = AppTest.from_string(source).run()
    assert not app.exception
    captions = " ".join(c.value for c in app.caption)
    assert (expected in captions) if expected else "/10" not in captions
    assert len(app.subheader) == 1 and app.subheader[0].value == "Recent Reviews"


def test_archived_live_review_is_not_perpetually_queued(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(
        "src.ordering.review_analysis.read_analysis",
        lambda _: pytest.fail("Archived row is not queued"),
    )
    app = AppTest.from_string("""
from src.ui.recent_reviews import render_reviews
render_reviews([{'review_id':'archive','review_text':'Original','source':'live_web','created_at':'2026-11-28T00:00:00Z','rating':None}], [], 'AZ Tea')
""").run()
    assert not app.exception
    assert any("Chưa có kết quả phân tích" in c.value for c in app.caption)


def test_explicit_follow_up_preserves_verified_scope(sales_fixture, monkeypatch):
    from src.sales.order_questions import answer

    monkeypatch.setattr(
        "src.sales.cross_repository.catalog",
        lambda _: [{"restaurant_id": "1803", "restaurant_name": "AZ Tea", "is_live_demo": True}],
    )
    result = answer(
        sales_fixture,
        "còn doanh thu",
        selected_id="145",
        today=date(2026, 11, 28),
        state={"restaurant_scope": ["1803"], "period_scope": ["2026-11-20", "2026-11-27"]},
    )
    assert result["query_plan"]["restaurant_ids"] == ["1803"]
    assert result["query_plan"]["start_date"] == "2026-11-20"
    assert result["query_plan"]["end_date"] == "2026-11-27"
    assert Decimal(str(result["sql_facts"][0]["value"])) == 32000
