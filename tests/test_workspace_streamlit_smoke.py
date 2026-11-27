"""Run the two product workspaces without starting AI inference."""

import tempfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
from streamlit.testing.v1 import AppTest, app_test

from src.foody import review_runtime
from src.monitoring import alerts, cost, operations
from src.ui import monitoring_view, sales_view


def test_two_workspaces_render_without_automatic_ai(monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(app_test, "TMP_DIR", SimpleNamespace(name=str(tmp_path)))
    monthly = {
        "period_start": date(2025, 5, 1),
        "delivered_sales": 100,
        "order_count": 2,
        "aov": 50,
        "cancellation_rate": 0,
        "mom_growth": None,
        "comparison_growth": None,
        "comparison_basis": "full_prior_month",
    }
    monkeypatch.setattr(
        sales_view,
        "sales_restaurants",
        lambda: [{"restaurant_id": "1", "restaurant_name": "Fixture", "restaurant_key": None}],
    )
    monkeypatch.setattr(
        sales_view,
        "sales_snapshot",
        lambda _id: {
            "monthly": [monthly],
            "weekly": [],
            "statuses": [],
            "summary": {"cancellation_rate": 0, "refund_rate": 0},
        },
    )
    monkeypatch.setattr(sales_view, "month_snapshot", lambda _id, _month: monthly)
    monkeypatch.setattr(
        monitoring_view,
        "prometheus_snapshot",
        lambda: {name: None for name in monitoring_view.QUERIES},
    )
    monkeypatch.setattr(operations, "health_summary", lambda: {"qwen": "HEALTHY"})
    monkeypatch.setattr(
        operations,
        "pipeline_snapshot",
        lambda: {
            "status": "SUCCESS",
            "quality_gate": "PASS",
            "processed_rows": 10,
            "last_success_utc": "2026-11-07T00:00:00+00:00",
            "duration_seconds": 12.0,
        },
    )
    monkeypatch.setattr(
        operations,
        "resource_snapshot",
        lambda: {"cpu_percent": 10, "host_memory_ratio": 0.5, "gpu_percent": None},
    )
    monkeypatch.setattr(
        cost,
        "resource_summary",
        lambda: {
            "total": {
                "request_count": 1,
                "total_tokens": 10,
                "generation_seconds": 2,
                "estimated_local_cost": None,
            },
            "cloud": {"status": "NOT_CONFIGURED"},
        },
    )
    monkeypatch.setattr(alerts, "fetch_alerts", lambda: [])
    monkeypatch.setattr(alerts, "record_alerts", lambda _items: [])
    monkeypatch.setattr(review_runtime, "MANIFEST", tmp_path / "missing.json")
    reviews = pd.DataFrame(
        [
            {
                "restaurant_id": "1",
                "restaurant_name": "Fixture",
                "review_id": "review-1",
                "review_timestamp": pd.Timestamp("2026-01-01"),
                "raw_rating": 8,
                "text": "Món ăn ngon",
                "predicted_sentiment": "positive",
                "predicted_aspects": ["food"],
                "detected_issues": [],
                "sentiment_confidence": 0.9,
            }
        ]
    )
    monkeypatch.setattr(review_runtime, "review_table", lambda: reviews)

    class DemoConnection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, *_args):
            return self

        def fetchall(self):
            return []

        def fetchone(self):
            return (0, 0, 0, 0)

    monkeypatch.setattr("src.warehouse.loader.connection", DemoConnection)
    monkeypatch.setattr(
        "src.ordering.menu.list_live_restaurants",
        lambda _conn: [
            {"restaurant_id": key, "restaurant_name": f"Fixture {key}"}
            for key in ("2642", "1803", "145")
        ],
    )
    monkeypatch.setattr(
        "src.ordering.service.live_daily_facts",
        lambda _conn, key: {
            "restaurant_id": key,
            "order_count": 0,
            "delivered_count": 0,
            "delivered_revenue": 0,
            "cancelled_count": 0,
        },
    )

    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "app/app.py", default_timeout=20
    ).run()
    assert not app.exception
    assert [option.split("  ", 1)[-1] for option in app.sidebar.radio[0].options] == [
        "Business Intelligence",
        "System Monitor",
    ]
    assert any("Business Intelligence" in item.value for item in app.markdown)
    assert not any(
        "Live demo analytics are temporarily unavailable" in item.value for item in app.error
    )
    assert [tab.label for tab in app.tabs[:4]] == ["Overview", "Sales", "Reviews", "Ask AI"]
    assert len([widget for widget in app.selectbox if widget.label == "Restaurant"]) == 3
    assert any("Recent Reviews" in item.value for item in app.subheader)
    assert any("Ask Review AI" in item.value for item in app.subheader)

    app.sidebar.radio[0].set_value("System Monitor").run()
    assert not app.exception
    assert any("System Monitor" in item.value for item in app.markdown)
    assert any("Model Evaluation" in item.value for item in app.subheader)
