import sys
from typing import Any

import pytest


@pytest.fixture(autouse=True)
def isolated_operational_telemetry(monkeypatch, tmp_path):
    """All fixture telemetry belongs to the test, never accepted LLMOps state."""
    from src.rag import monitoring
    monkeypatch.setenv("FOODY_ANALYTICS_TRACE_PATH", str(tmp_path / "analytics_traces.sqlite3"))
    monkeypatch.setenv('FOODY_GENERAL_SQL_ENABLED','false')

    original = monitoring.record

    def record(*args, **kwargs):
        kwargs.setdefault("path", tmp_path / "llmops.sqlite")
        return original(*args, **kwargs)

    for module in tuple(sys.modules.values()):
        namespace = getattr(module, "__dict__", {})
        if namespace.get("record") is original:
            monkeypatch.setattr(module, "record", record)


@pytest.fixture
def product() -> dict[str, Any]:
    return {
        "product_id": "123",
        "shop_id": "42",
        "product_name": " Tai nghe ",
        "price": "₫199.000",
        "rating": "4,8",
        "sold_count": "Đã bán 1,2k",
        "keyword": "tai nghe",
        "crawl_timestamp": "2026-10-03T07:00:00+07:00",
    }
