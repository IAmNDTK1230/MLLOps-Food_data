"""Public-demo gates; no database, network, models or cloud calls."""

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app import api as backend
from src.security import public_ordering as guard


def test_invitation_fails_closed(monkeypatch):
    monkeypatch.delenv("FOODY_PUBLIC_ORDERING_CODE", raising=False)
    with pytest.raises(HTTPException) as error:
        guard.require_invitation("", "a" * 32)
    assert error.value.status_code == 503
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_CODE", "demo-test-only-code")
    monkeypatch.setenv("FOODY_ORDERING_OPERATOR_TOKEN", "demo-test-only-code")
    with pytest.raises(HTTPException) as error:
        guard.require_invitation("demo-test-only-code", "a" * 32)
    assert error.value.status_code == 503
    monkeypatch.setenv("FOODY_ORDERING_OPERATOR_TOKEN", "operator-test-only-different-value")
    with pytest.raises(HTTPException) as error:
        guard.require_invitation("wrong", "a" * 32)
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        guard.require_invitation("demo-test-only-code", None)
    assert error.value.status_code == 400
    guard.require_invitation("demo-test-only-code", "a" * 32)


def test_public_routes_reject_before_database_or_model_import(monkeypatch):
    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    monkeypatch.delenv("FOODY_PUBLIC_ORDERING_CODE", raising=False)
    with pytest.raises(HTTPException) as error:
        backend.ordering_create(backend.NewOrder(
            restaurant_id="test", lines=[{"variant_id": "test", "quantity": 1}]
        ), idempotency_key="a" * 32, x_foody_demo_code=None)
    assert error.value.status_code == 503
    with pytest.raises(HTTPException) as error:
        backend.ordering_review("test", backend.NewReview(rating=5, comment="test"))
    assert error.value.status_code == 403


def test_limiter_expires_and_bounds_memory(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(guard, "monotonic", lambda: clock[0])
    limiter = guard.WindowLimit(2, 60)
    assert limiter.allow() and limiter.allow()
    assert not limiter.allow()
    assert len(limiter.events) == 2
    clock[0] = 60.0
    assert limiter.allow()
    assert len(limiter.events) == 1


def test_order_fields_are_bounded():
    with pytest.raises(ValidationError):
        backend.NewOrder(restaurant_id="x" * 81, lines=[{"variant_id": "test", "quantity": 1}])
    with pytest.raises(ValidationError):
        backend.OrderLine(variant_id="test", quantity=True)
    with pytest.raises(ValidationError):
        backend.NewReview(rating=5, comment="x" * 4001)


def test_api_error_preserves_http_status(monkeypatch):
    from types import SimpleNamespace

    from app import ordering as web

    monkeypatch.setattr(web.requests, "request", lambda *a, **k: SimpleNamespace(
        status_code=403, json=lambda: {"detail": "Cần mã mời demo hợp lệ."}
    ))
    with pytest.raises(web.APIError) as error:
        web.api_call("POST", "/ordering/orders")
    assert error.value.status == 403


def test_middleware_rejects_excess_without_calling_application(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    monkeypatch.setattr(guard, "write_limit", guard.WindowLimit(0))

    async def forbidden(request):
        pytest.fail("Throttled request must not reach database/application")

    response = asyncio.run(backend.public_demo_limits(
        SimpleNamespace(url=SimpleNamespace(path="/ordering/orders"), method="POST"), forbidden
    ))
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"


def test_public_navigation_hides_operator(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace

    from streamlit.testing.v1 import AppTest

    from app import ordering as web

    monkeypatch.setenv("FOODY_PUBLIC_ORDERING_DEMO", "true")
    monkeypatch.setattr(web.requests, "request", lambda *a, **k: SimpleNamespace(
        status_code=200, json=lambda: []
    ))
    result = AppTest.from_file(str(Path(web.__file__))).run(timeout=15)
    assert not result.exception
    assert result.radio[0].options == ["Đặt món"]
    assert all(widget.proto.type != "password" for widget in result.text_input)
    assert not result.warning
    assert all(button.key != "toggle_theme" for button in result.button)
    result.session_state["ordering_dark"] = True
    result.run()
    assert result.session_state["ordering_dark"] is True
    assert all(button.key != "toggle_theme" for button in result.button)
