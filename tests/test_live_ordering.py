"""Deterministic menu, sentiment, and transactional live-demo invariants."""

import os
from decimal import Decimal

import pytest

from src.ordering.menu import LIVE_IDS, list_menu, menu_source
from src.ordering.sentiment import overall_sentiment
from src.ordering.service import change_status, create_order, live_daily_facts, submit_review
from src.sales.live_demo import answer_live_demo


def test_authoritative_menu_has_only_priced_orderable_variants():
    items = menu_source()["items"]
    assert {item["restaurant_id"] for item in items} == set(LIVE_IDS)
    assert len(items) == 46
    assert sum(len(item["variants"]) for item in items) == 84
    assert sum(not item["is_available"] for item in items) == 6
    assert all(
        isinstance(variant["unit_price"], int) and variant["unit_price"] > 0
        for item in items
        for variant in item["variants"]
    )


@pytest.mark.parametrize(
    ("aspects", "expected"),
    [
        ([], "NEUTRAL"),
        (["positive"], "POSITIVE"),
        (["negative"], "NEGATIVE"),
        (["neutral"], "NEUTRAL"),
        (["positive", "negative"], "NEUTRAL"),
        (["positive", "neutral"], "NEUTRAL"),
        (["negative", "neutral"], "NEUTRAL"),
    ],
)
def test_one_shared_overall_sentiment_rule(aspects, expected):
    value, reason = overall_sentiment([{"sentiment": label} for label in aspects])
    assert value == expected
    assert (reason == "No aspect confidently detected") == (not aspects)


def test_invalid_order_quantity_or_restaurant_fails_before_database_access():
    class NoDatabase:
        def execute(self, *_args, **_kwargs):
            pytest.fail("Invalid request reached PostgreSQL")

    for quantity in (0, -1, True, 100):
        with pytest.raises(ValueError):
            create_order(NoDatabase(), "145", [{"variant_id": "any", "quantity": quantity}])
    with pytest.raises(ValueError):
        create_order(NoDatabase(), "999", [{"variant_id": "any", "quantity": 1}])


@pytest.mark.skipif(
    not os.getenv("FOODY_TEST_DATABASE_URL"),
    reason="requires explicitly configured local test PostgreSQL",
)
def test_live_lifecycle_postgres_rollback():
    import psycopg

    with psycopg.connect(os.environ["FOODY_TEST_DATABASE_URL"]) as conn:
        variant = next(
            variant
            for item in list_menu(conn, "145")
            for variant in item["variants"]
            if variant["unit_price"] == 65000
        )
        before = live_daily_facts(conn, "145")
        question = "Tổng doanh thu live demo hôm nay của Starbucks là bao nhiêu?"
        before_answer = answer_live_demo(conn, "145", question)
        order = create_order(conn, "145", [{"variant_id": variant["variant_id"], "quantity": 1}])
        assert order["total_amount"] == Decimal("65000")
        assert live_daily_facts(conn, "145")["delivered_revenue"] == before["delivered_revenue"]
        with pytest.raises(ValueError, match="delivered"):
            submit_review(conn, order["order_id"], 5, "Good")
        for expected in ("PREPARING", "DELIVERING"):
            assert change_status(conn, order["order_id"])["status"] == expected
            assert live_daily_facts(conn, "145")["delivered_count"] == before["delivered_count"]
        assert change_status(conn, order["order_id"])["status"] == "DELIVERED"
        with pytest.raises(ValueError, match="undelivered"):
            change_status(conn, order["order_id"], cancel=True)
        after = live_daily_facts(conn, "145")
        assert after["delivered_count"] == before["delivered_count"] + 1
        assert after["delivered_revenue"] == before["delivered_revenue"] + Decimal("65000")
        after_answer = answer_live_demo(conn, "145", question)
        assert (
            after_answer["sql_facts"][0]["delivered_sales"]
            - before_answer["sql_facts"][0]["delivered_sales"]
            == 65000
        )

        def fake_phobert(_text):
            return {
                "aspects": [
                    {"label": "FOOD#QUALITY", "sentiment": "positive", "score": 0.9},
                    {"label": "SERVICE#GENERAL", "sentiment": "negative", "score": 0.8},
                ],
                "metadata": {"version": "test"},
            }

        review = submit_review(
            conn, order["order_id"], 4, "Good food; slow service", predict=fake_phobert
        )
        assert review["overall_sentiment"] == "NEUTRAL"
        with pytest.raises(ValueError, match="already"):
            submit_review(conn, order["order_id"], 4, "Again", predict=fake_phobert)
        cancelled = create_order(
            conn, "145", [{"variant_id": variant["variant_id"], "quantity": 1}]
        )
        assert change_status(conn, cancelled["order_id"], cancel=True)["status"] == "CANCELLED"
        end = live_daily_facts(conn, "145")
        assert end["cancelled_count"] == before["cancelled_count"] + 1
        assert end["delivered_revenue"] == after["delivered_revenue"]
        conn.rollback()
