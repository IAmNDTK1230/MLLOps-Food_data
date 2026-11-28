"""Capability security, local persistence and the post-delivery dialog."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from src.ordering import public_reviews as reviews


@pytest.fixture
def private_store(monkeypatch, tmp_path):
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    monkeypatch.setenv("FOODY_PUBLIC_TRACKING_KEY", "isolated-test-tracking-key-" + "x" * 32)
    path = tmp_path / "separate_demo_reviews.sqlite3"
    monkeypatch.setenv("FOODY_PUBLIC_REVIEW_DB", str(path))
    return path


def test_capabilities_are_per_order_and_fail_closed(private_store, monkeypatch):
    assert reviews.tracking_secret("one") != reviews.tracking_secret("two")

    def no_database():
        pytest.fail("Invalid proof must fail before database access")

    for proof in (None, "shared-invitation", reviews.tracking_secret("two")):
        with pytest.raises(HTTPException) as error:
            reviews.owned_delivered("one", proof, no_database)
        assert error.value.status_code == 403
    monkeypatch.delenv("FOODY_PUBLIC_TRACKING_KEY")
    with pytest.raises(HTTPException) as error:
        reviews.tracking_secret("one")
    assert error.value.status_code == 503


@pytest.mark.parametrize("source,marker,status,expected", [
    ("historical", reviews.DATASET, "DELIVERED", 403),
    ("live_web", None, "DELIVERED", 403),
    ("live_web", reviews.DATASET, "PENDING", 409),
    ("live_web", reviews.DATASET, "PREPARING", 409),
    ("live_web", reviews.DATASET, "DELIVERING", 409),
    ("live_web", reviews.DATASET, "CANCELLED", 409),
])
def test_only_marked_delivered_orders_qualify(private_store, source, marker, status, expected):
    class Conn:
        def execute(self, *args): return self
        def fetchone(self): return source, marker, status

    @contextmanager
    def connect(): yield Conn()

    with pytest.raises(HTTPException) as error:
        reviews.owned_delivered("one", reviews.tracking_secret("one"), connect)
    assert error.value.status_code == expected


@pytest.mark.parametrize("payload", [{}, {"rating": 0}, {"rating": 6}, {"rating": True},
    {"rating": "5"}, {"rating": 5, "aspects": {"food": 0}},
    {"rating": 5, "aspects": {"unknown": 4}}, {"rating": 5, "comment": "x" * 1001},
    {"rating": 5, "comment": "bad\x00text"}])
def test_invalid_reviews(payload):
    with pytest.raises(ValidationError):
        reviews.DemoReview(**payload)


@pytest.mark.parametrize("rating", [1, 2, 3, 4, 5])
def test_rating_only_with_empty_optional_comment_is_valid(rating):
    assert reviews.DemoReview(rating=rating, comment="  ").comment == "  "


def test_persistence_is_atomic_idempotent_and_separate(private_store):
    body = reviews.DemoReview(rating=5, aspects={"food": 4, "packaging": 5}, comment="Rất tốt")
    assert reviews.read_review("one") is None
    assert not private_store.exists()  # reads never create the store
    with ThreadPoolExecutor(max_workers=4) as pool:
        saved = list(pool.map(lambda _: reviews.save_review("one", body), range(4)))
    assert sum(not record["idempotent_replay"] for record in saved) == 1
    assert all(record["stored"] for record in saved)
    assert reviews.read_review("one")["comment"] == "Rất tốt"
    with pytest.raises(HTTPException) as error:
        reviews.save_review("one", reviews.DemoReview(rating=1))
    assert error.value.status_code == 409
    import sqlite3
    with sqlite3.connect(private_store) as conn:
        assert conn.execute("SELECT count(*) FROM demo_reviews").fetchone()[0] == 1
        assert conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == [("demo_reviews",)]


def test_completed_modal_prompt_policy_and_manual_reopen(monkeypatch):
    from types import SimpleNamespace

    from streamlit.testing.v1 import AppTest

    from app import ordering as web

    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    calls = []
    opened = []
    # AppTest reruns the whole script for dialog widgets, unlike the browser's
    # dialog-fragment event loop. Test the opening policy here; real browser
    # interactions exercise the form, skip, stars and submit separately.
    monkeypatch.setattr(web, "_public_review_dialog", lambda oid: opened.append(oid))

    def request(method, url, **kwargs):
        calls.append((method, url))
        if url.endswith("/restaurants"):
            body = [{"restaurant_id": "145", "restaurant_name": "Isolated Cafe"}]
        elif url.endswith("/public-review"):
            assert method == "GET"
            assert kwargs["headers"]["X-Foody-Order-Secret"] == "test-order-capability"
            body = {"review": None}
        else:
            body = {"order_id": "ISOLATED", "status": "DELIVERED", "total_amount": 22000,
                    "restaurant_name": "Isolated Cafe", "public_review_eligible": True,
                    "created_at": "2026-11-27T00:00:00Z", "delivered_at": "2026-11-27T00:01:00Z"}
        return SimpleNamespace(status_code=200, json=lambda: body)

    monkeypatch.setattr(web.requests, "request", request)
    def panel():
        from app import ordering
        ordering._public_review_panel("ISOLATED", {"public_review_eligible": True})

    at = AppTest.from_function(panel, default_timeout=20)
    at.session_state["ordering_order_secrets"] = {"ISOLATED": "test-order-capability"}
    at.run()
    assert not at.exception
    assert "ISOLATED" in at.session_state["ordering_review_prompted"]
    assert opened == ["ISOLATED"]
    at.run()
    assert opened == ["ISOLATED"]
    at.button(key="reopen_review_ISOLATED").click().run()
    assert not at.exception and opened == ["ISOLATED", "ISOLATED"]
    assert all(method == "GET" for method, _ in calls)
