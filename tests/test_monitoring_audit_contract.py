"""Offline regressions: no live requests, cloud calls, models or persistent ledger."""

import ast
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from threading import Event, Thread
from time import perf_counter
from types import SimpleNamespace

from src.monitoring import metrics
from src.sales.cross_hybrid import review_answer


def test_scrape_returns_while_collector_is_blocked_and_only_starts_one_worker(monkeypatch):
    from app import api as backend
    from src.monitoring import operations

    started, release = Event(), Event()
    workers, calls = [], []

    def collect():
        calls.append(1)
        started.set()
        assert release.wait(3)

    def factory(**kwargs):
        worker = Thread(**kwargs)
        workers.append(worker)
        return worker

    clock = [0.0]
    cache = operations._CachedCollector(collect, clock=lambda: clock[0], thread_factory=factory)
    monkeypatch.setattr(operations, "_PROMETHEUS_COLLECTOR", cache)
    try:
        before = perf_counter()
        response = backend.metrics()
        assert perf_counter() - before < 0.5
        assert response.status_code == 200
        assert b"foody_api_requests" in response.body
        assert started.wait(1)
        for _ in range(20):
            operations.refresh_prometheus()
        assert calls == [1]
    finally:
        release.set()
        for worker in workers:
            worker.join(1)
    operations.refresh_prometheus()
    assert len(workers) == 1  # Fresh cache is reused, no probe per scrape.
    clock[0] = 16
    operations.refresh_prometheus()
    workers[-1].join(1)
    assert len(workers) == 2


def test_cached_collector_failure_staleness_and_recovery_do_not_claim_health():
    from src.monitoring.operations import _CachedCollector

    now, stale, fail, workers = [0.0], [], [False], []

    def collect():
        if fail[0]:
            raise TimeoutError("isolated probe timeout")

    def factory(**kwargs):
        worker = Thread(**kwargs)
        workers.append(worker)
        return worker

    cache = _CachedCollector(
        collect, clock=lambda: now[0], thread_factory=factory, on_stale=lambda: stale.append(True)
    )
    assert cache._last_finished is None
    cache.request()
    workers[-1].join(1)
    assert cache._last_finished == 0
    now[0], fail[0] = 16, True
    cache.request()
    workers[-1].join(1)
    assert cache._last_finished == 0 and not cache._running
    now[0] = 61
    cache.request()
    workers[-1].join(1)
    assert stale and cache._last_finished == 0
    now[0], fail[0] = 77, False
    cache.request()
    workers[-1].join(1)
    assert cache._last_finished == 77


ROOT = Path(__file__).resolve().parents[1]


def test_cross_review_records_returned_rag_telemetry_once(monkeypatch):
    telemetry = {
        "status": "correct_insufficient",
        "generation_mode": "none",
        "query_route": "GENERAL_SUMMARY",
        "retrieval_latency_ms": 25,
        "evidence_count": 0,
    }
    monkeypatch.setitem(
        sys.modules,
        "src.rag_v3.retriever",
        SimpleNamespace(cached_retriever=lambda: SimpleNamespace(metadata={})),
    )
    monkeypatch.setitem(
        sys.modules,
        "src.rag_v3.cli",
        SimpleNamespace(selected_v3_gateway=lambda: nullcontext(None)),
    )
    monkeypatch.setitem(
        sys.modules,
        "src.rag_v3.service",
        SimpleNamespace(
            answer_question_v3=lambda *a: (
                SimpleNamespace(answer="Insufficient evidence", generation_mode="none"),
                [],
                telemetry,
                {},
                None,
            )
        ),
    )
    before = metrics.RAG_REQUESTS.labels(status="correct_insufficient")._value.get()
    observations = metrics.RAG_RETRIEVAL_LATENCY._sum.get()
    plan = SimpleNamespace(start_date="2026-01-01", end_date="2026-01-31", negative=False)
    result = review_answer(None, "Customer experience?", plan, [])
    assert result["telemetry"] is telemetry
    assert metrics.RAG_REQUESTS.labels(status="correct_insufficient")._value.get() == before + 1
    assert abs(metrics.RAG_RETRIEVAL_LATENCY._sum.get() - observations - 0.025) < 1e-8


def test_dashboard_uses_current_cross_counter_and_backend_gauges():
    dashboard = json.loads(
        (ROOT / "devops/grafana/dashboards/foody-devops.json").read_text(encoding="utf8")
    )
    panels = {p["id"]: p for p in dashboard["panels"]}
    assert panels[12]["targets"][0]["expr"] == 'sum(cross_analysis_requests_total{job="foody-api"})'
    for key in (23, 24, 27, 38):
        assert '{job="foody-api"}' in panels[key]["targets"][0]["expr"]
    # Submission owner explicitly requested removal of every currently empty
    # panel, while the collectors themselves remain registered and testable.
    removed = {4, 5, 6, 7, 11, 13, 15, 16, 18, 21, 36, 39}
    assert removed.isdisjoint(panels)
    assert len(panels) == 21


def test_requested_placeholder_preserves_chat_key_and_limit():
    tree = ast.parse((ROOT / "src/ui/cross_chat_view.py").read_text(encoding="utf8"))
    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "chat_input"
    ]
    assert len(calls) == 1
    assert (
        ast.literal_eval(calls[0].args[0]) == "Đặt câu hỏi về đánh giá và trải nghiệm khách hàng..."
    )
    assert {k.arg: ast.literal_eval(k.value) for k in calls[0].keywords} == {
        "key": "canonical_cross_chat",
        "max_chars": 2000,
    }
