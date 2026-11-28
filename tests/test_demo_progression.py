"""Deterministic progression and tracking presentation, without accepted data."""

from datetime import UTC, datetime, timedelta

import pytest

from src.ordering.demo_progression import due_transitions, start_worker
from src.ui.ordering_styles import theme_css


@pytest.mark.parametrize("seconds,expected", [
    (-5, ()), (0, ()), (14, ()), (15, ("PREPARING",)),
    (30, ("PREPARING", "DELIVERING")),
    (45, ("PREPARING", "DELIVERING", "DELIVERED")),
])
def test_elapsed_time_boundaries(seconds, expected):
    created = datetime(2026, 11, 27, tzinfo=UTC)
    assert due_transitions("PENDING", created, created + timedelta(seconds=seconds)) == expected


def test_final_cancelled_ahead_and_unknown_dates_do_not_advance():
    created = datetime(2026, 11, 27, tzinfo=UTC)
    for status in ("CANCELLED", "DELIVERED", "Delivered"):
        assert not due_transitions(status, created, created + timedelta(days=1))
    assert not due_transitions("DELIVERING", created, created + timedelta(seconds=15))
    assert not due_transitions("PENDING", created.replace(tzinfo=None), created)


def test_worker_disabled_outside_public_mode(monkeypatch):
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "false")
    stop, thread = start_worker()
    assert thread is None
    stop.set()


def test_shared_theme_tokens():
    for dark in (False, True):
        css = theme_css(dark)
        for token in ("bg", "surface", "text", "muted", "placeholder", "on-pill", "on-primary"):
            assert "--foody-" + token + ":" in css
        assert "button:disabled" in css and "focus-visible" in css


def test_both_palettes_meet_text_contrast():
    import re

    def luminance(value):
        rgb = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
        return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))

    for dark in (False, True):
        tokens = dict(re.findall(r"--foody-([a-z-]+):(#[a-fA-F0-9]{6})", theme_css(dark)))
        for foreground, background in (("text", "bg"), ("text", "surface"),
                                       ("muted", "surface"), ("placeholder", "surface"),
                                       ("accent", "surface"), ("on-pill", "pill"),
                                       ("on-primary", "primary")):
            values = sorted((luminance(tokens[foreground]), luminance(tokens[background])))
            assert (values[1] + 0.05) / (values[0] + 0.05) >= 4.5


def test_tracking_manual_refresh_and_public_review_stays_hidden(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace

    from streamlit.testing.v1 import AppTest

    from app import ordering as web

    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    calls = []
    status = ["PENDING"]

    def request(method, url, **kwargs):
        calls.append((method, url))
        if url.endswith("/restaurants"):
            body = [{"restaurant_id": "145", "restaurant_name": "Test Cafe"}]
        elif "/ordering/orders/" in url:
            body = {"order_id": "ISOLATED", "status": status[0], "total_amount": 22000,
                    "created_at": "2026-11-27T00:00:00Z"}
        else:
            raise AssertionError(url)
        return SimpleNamespace(status_code=200, json=lambda: body)

    monkeypatch.setattr(web.requests, "request", request)
    at = AppTest.from_file(str(Path(web.__file__)), default_timeout=15)
    at.query_params.update({"restaurant": "145", "order": "ISOLATED"})
    at.run()
    assert not at.exception
    assert any("Đơn hàng đã được ghi nhận thành công." == x.value for x in at.success)
    assert all("PENDING" not in x.value for x in at.success)
    status[0] = "DELIVERED"
    before = len(calls)
    at.button(key="refresh_tracking").click().run()
    assert not at.exception and len(calls) > before
    assert any("Đơn hàng đã hoàn thành!" in x.value for x in at.success)
    assert not at.text_area and not at.info and not at.warning
    assert all(method == "GET" for method, _ in calls)
