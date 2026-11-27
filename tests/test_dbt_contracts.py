"""Synthetic SQL contracts; no warehouse, real datasets, model inference or migrations."""

import sqlite3
from pathlib import Path

import pytest
import sqlglot
from jinja2 import Environment

from scripts.ci.dbt_contracts import validate_project
from scripts.ci.parse_dbt import PROJECTS

ROOT = Path(__file__).resolve().parents[1]


def render(path):
    env = Environment()
    env.globals.update(config=lambda **kw: "", ref=lambda name: name)
    sql = env.from_string((ROOT / path).read_text(encoding="utf-8-sig")).render()
    tree = sqlglot.parse_one(sql, read="snowflake")
    from sqlglot import exp

    tree = tree.transform(
        lambda n: exp.Anonymous(
            this="DATE_TRUNC", expressions=[exp.Literal.string(n.args["unit"].name), n.this]
        )
        if isinstance(n, exp.TimestampTrunc)
        else n
    )
    return tree.sql(dialect="sqlite")


@pytest.mark.parametrize("project", PROJECTS)
def test_models_resolve_only_supported_columns(project):
    report = validate_project(project)
    assert report["status"] == "PASS"
    assert all(model["columns"] for model in report["models"])


def test_legacy_cross_uses_existing_monthly_aggregates_and_explicit_coverage():
    with sqlite3.connect(":memory:") as db:
        db.execute(
            "CREATE TABLE restaurant_monthly_sales(restaurant_id TEXT,period_start TEXT,order_count INT,gross_sales REAL,delivered_count INT,delivered_sales REAL,cancelled_count INT,refunded_count INT,aov REAL,cancellation_rate REAL,refund_rate REAL)"
        )
        db.execute(
            "INSERT INTO restaurant_monthly_sales VALUES('r1','2026-01-01',3,170,2,120,1,0,60,.3333,0)"
        )
        db.execute(
            "CREATE TABLE restaurant_monthly_reviews(restaurant_id TEXT,period_start TEXT,review_count INT,rating_count INT,average_rating REAL)"
        )
        db.executemany(
            "INSERT INTO restaurant_monthly_reviews VALUES(?,?,?,?,?)",
            [("r1", "2026-01-01", 2, 2, 8), ("r2", "2026-02-01", 1, 1, 7)],
        )
        db.execute("CREATE TABLE dim_restaurant(restaurant_id TEXT,restaurant_name TEXT)")
        db.executemany("INSERT INTO dim_restaurant VALUES(?,?)", [("r1", "one"), ("r2", "two")])
        cursor = db.execute(render("dbt/models/marts/mart_cross_analysis.sql"))
        rows = {r[1]: dict(zip([d[0] for d in cursor.description], r, strict=True)) for r in cursor}
    assert rows["r1"]["delivered_sales"] == 120 and rows["r1"]["gross_sales"] == 170
    assert rows["r1"]["aov"] == 60 and rows["r1"]["review_count"] == 2
    assert rows["r2"]["has_sales_period"] == 0 and rows["r2"]["order_count"] is None
    assert "positive_reviews" not in rows["r1"] and rows["r1"]["data_scope"] == "csv_foundation"


def test_canonical_cross_preserves_delivered_and_eligible_review_denominators():
    class CountIf:
        def __init__(self):
            self.value = 0

        def step(self, value):
            self.value += bool(value)

        def finalize(self):
            return self.value

    with sqlite3.connect(":memory:") as db:
        db.create_aggregate("COUNT_IF", 1, CountIf)
        db.create_function("DATE_TRUNC", 2, lambda unit, value: value[:7] + "-01")
        db.execute(
            "CREATE TABLE stg_orders(order_date TEXT,restaurant_id TEXT,restaurant_name TEXT,sales_amount REAL,total_amount REAL,order_status TEXT)"
        )
        db.executemany(
            "INSERT INTO stg_orders VALUES(?,?,?,?,?,?)",
            [
                ("2026-01-03", "r1", "one", 90, 100, "Delivered"),
                ("2026-01-04", "r1", "one", 50, 50, "CANCELLED"),
                ("2026-01-05", "r1", "one", 20, None, "DELIVERED"),
            ],
        )
        db.execute(
            "CREATE TABLE stg_reviews(review_date TEXT,restaurant_id TEXT,restaurant_name TEXT,rating REAL,source TEXT,is_valid_sentiment INT,overall_sentiment TEXT,relevance_label TEXT)"
        )
        db.executemany(
            "INSERT INTO stg_reviews VALUES(?,?,?,?,?,?,?,?)",
            [
                ("2026-01-06", "r1", "one", 8, "historical", 1, "POSITIVE", "RELEVANT"),
                ("2026-01-07", "r1", "one", 4, "live_web", 1, "NEGATIVE", "RELEVANT"),
                ("2026-01-08", "r1", "one", 1, "historical", 0, "POSITIVE", "NOT_RELEVANT"),
                ("2026-01-09", "r1", "one", 6, "historical", 0, None, None),
            ],
        )
        cursor = db.execute(
            render("dbt_foody/foody_analytics/models/marts/mart_cross_analysis.sql")
        )
        row = dict(zip([d[0] for d in cursor.description], cursor.fetchone(), strict=True))
    assert row["delivered_revenue"] == 120 and row["delivered_orders"] == 2
    assert row["total_sales"] == 160 and row["total_reviews"] == 4
    assert (
        row["eligible_reviews"] == 2
        and row["positive_reviews"] == 1
        and row["negative_reviews"] == 1
    )
    assert row["positive_rate"] == 0.5 and row["negative_rate"] == 0.5
    assert row["avg_rating_10"] == 5.75 and row["relevant_reviews"] == 2
