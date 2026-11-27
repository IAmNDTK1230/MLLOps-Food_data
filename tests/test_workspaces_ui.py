"""Business Intelligence and System Monitor navigation."""

from app import app as dashboard
from src.foody import review_runtime
from src.ui.monitoring_view import _value


def test_exactly_two_workspaces():
    assert list(dashboard.WORKSPACES) == ["Business Intelligence", "System Monitor"]


def test_review_workspace_reuses_one_restaurant_selection(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(review_runtime, "MANIFEST", tmp_path / "missing.json")
    monkeypatch.setattr(dashboard, "header", lambda *args: calls.append(args))
    monkeypatch.setattr(
        "src.ui.review_analysis_view.render_review_analysis", lambda: calls.append("analyze")
    )
    monkeypatch.setattr(
        "src.ui.cross_intelligence_view.render_cross_intelligence", lambda: calls.append("cross")
    )
    monkeypatch.setattr(
        dashboard,
        "choose_restaurant",
        lambda: (calls.append("select") or "key", {"restaurant_name": "Fixture"}),
    )
    monkeypatch.setattr(
        dashboard,
        "restaurant_page",
        lambda key, summary, **kwargs: calls.append(("overview", key, kwargs["embedded"])),
    )
    monkeypatch.setattr(
        dashboard,
        "explorer_page",
        lambda key, **kwargs: calls.append(("reviews", key, kwargs["embedded"])),
    )
    monkeypatch.setattr(
        dashboard,
        "analyst_page",
        lambda key, **kwargs: calls.append(("ai", key, kwargs["embedded"])),
    )
    dashboard.review_workspace()
    assert calls.count("select") == 1
    assert "Foody Reviews" in calls[0][2]
    assert calls[-6:] == [
        "analyze",
        "select",
        ("overview", "key", True),
        ("reviews", "key", True),
        ("ai", "key", True),
        "cross",
    ]


def test_prometheus_snapshot_number_parsing_is_bounded():
    assert _value({"status": "success", "data": {"result": [{"value": [0, "12"]}]}}) == 12
    assert _value({"status": "success", "data": {"result": []}}) is None
    assert _value({"status": "success", "data": {"result": [{"value": [0, "NaN"]}]}}) is None
