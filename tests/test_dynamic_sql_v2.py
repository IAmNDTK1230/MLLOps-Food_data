"""Pure generalized contracts; no model, production data or cloud connection."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.review3.evaluate_dynamic_sql import CAT, TABLES
from src.sales.dynamic_sql_v2 import (
    JsonClient,
    plan_prompt,
    propose,
    sql_prompt,
    validate_candidate,
)
from src.sales.general_sql import Proposal, SemanticPlan, compile_metrics

CONTEXT = {"start": "2026-01-01", "end": "2026-03-31", "restaurant_ids": []}


def test_original_protocol_and_results_immutable():
    expected = {
        "frozen_tasks.json": "3e2815e7430d6ca27dcdad69534fcb4fc3dd4c4bb30b39a2839a7ed758d360ee",
        "heldout_addendum.json": "d687999f9cb9d3fe1445238ba609ed05f16023a97b2ed0bd99d7c00be1b06a17",
        "dynamic_results.jsonl": "af3503d1f5e4bd924771cd24ba8475682bec7d15b93166f096b2d4f6f88249a0",
        "summary.json": "ccdaf92a89d0e21a679ce7f6dde5844b26d0848403e65532fb3c3af2c2186dae",
    }
    for name, sha in expected.items():
        assert (
            hashlib.sha256(
                (Path("reports/analytics_generalization") / name).read_bytes()
            ).hexdigest()
            == sha
        )
    assert (
        hashlib.sha256(Path("src/sales/general_sql.py").read_bytes()).hexdigest()
        == "2352cd05053d999b836a6ba1cbab08a04c701a68bd8be579f20d4bbb3ae46bb6"
    )


@pytest.mark.parametrize(
    "dims,grain", [([], None), (["period"], "month"), (["restaurant_id", "period"], "week")]
)
def test_scoped_metric_algebra_still_valid(dims, grain):
    plan = SemanticPlan(
        metrics=["delivered_revenue", "negative_review_count"], dimensions=dims, grain=grain
    )
    assert validate_candidate(
        Proposal(plan=plan, sql=compile_metrics(plan, TABLES)), CONTEXT, CAT, TABLES
    )


@pytest.mark.parametrize(
    "where",
    [
        "order_date <= '2026-01-01' AND order_date >= '2026-03-31'",
        "order_date >= '2026-01-01' AND order_date <= '2026-03-31' AND restaurant_id <> '1803'",
    ],
)
def test_literal_presence_does_not_prove_scope(where):
    plan = SemanticPlan(metrics=["delivered_revenue"])
    if "restaurant_id" in where:
        plan.restaurant_ids = ["1803"]
    sql = f"SELECT SUM(total_amount) AS delivered_revenue FROM {TABLES['orders']} WHERE {where} LIMIT 100"
    with pytest.raises(ValueError):
        validate_candidate(
            Proposal(plan=plan, sql=sql),
            {**CONTEXT, "restaurant_ids": plan.restaurant_ids},
            CAT,
            TABLES,
        )


def test_sql_prompt_contains_no_compiler_or_gold_answer():
    p = SemanticPlan(metrics=["delivered_revenue"])
    _, text = sql_prompt(p, TABLES)
    assert "orders_agg AS" not in text and "expected" not in text
    assert list(json.loads(text)["schema"]) == [TABLES["orders"]]
    assert "schema" not in json.loads(plan_prompt("A generic metric request", CONTEXT, CAT)[1])


def test_scalar_cannot_acquire_an_unrequested_time_dimension():
    plan = SemanticPlan(metrics=["delivered_revenue"])
    sql = "SELECT DATE_TRUNC('DAY',order_date) AS period,SUM(total_amount) AS delivered_revenue FROM FOODY.STAGING.STG_ORDERS WHERE order_date BETWEEN '2026-01-01' AND '2026-03-31' GROUP BY DATE_TRUNC('DAY',order_date) LIMIT 100"
    with pytest.raises(ValueError, match="exact_projection"):
        validate_candidate(Proposal(plan=plan, sql=sql), CONTEXT, CAT, TABLES)


def test_abstention_never_generates_sql_or_calls_the_compiler():
    value = {
        "mode": "INSUFFICIENT_DATA",
        "metrics": [],
        "dimensions": [],
        "grain": None,
        "sort": None,
        "limit": 100,
    }

    class Client:
        def request(self, *args):
            return value, {"raw": json.dumps(value)}

    p, e = propose(Client(), "A request outside the available schema", CONTEXT, CAT, TABLES)
    assert p.sql == "" and len(e["attempts"]) == 1


def test_one_correction_budget_is_shared_and_sql_not_autoaccepted():
    plan = {
        "mode": "DYNAMIC_QWEN_SQL",
        "metrics": ["delivered_revenue"],
        "dimensions": [],
        "grain": None,
        "sort": None,
        "limit": 100,
    }
    values = [
        {**plan, "dimensions": ["period"], "grain": "month"},
        plan,
        {"sql": "DELETE FROM ORDERS"},
    ]

    class Client:
        def request(self, *args):
            return values.pop(0), {"raw": "fixture"}

    proposal, evidence = propose(Client(), "Tính doanh thu toàn hệ thống", CONTEXT, CAT, TABLES)
    assert evidence["corrections"] == 1 and len(evidence["attempts"]) == 3
    assert proposal.sql == "DELETE FROM ORDERS"  # retained evidence, never executed
    with pytest.raises(ValueError):
        validate_candidate(proposal, CONTEXT, CAT, TABLES)


@pytest.mark.parametrize("kind", ["context", "truncation"])
def test_context_and_truncation_fail_closed(kind):
    completions = []

    class Session:
        def get(self, *a, **kw):
            return result({"default_generation_settings": {"n_ctx": 2048}})

        def post(self, url, **kw):
            if url.endswith("/apply-template"):
                return result({"prompt": "fixture"})
            if url.endswith("/tokenize"):
                return result({"tokens": [1] * (2000 if kind == "context" else 10)})
            completions.append(kw["json"])
            return result({"choices": [{"message": {"content": "{}"}, "finish_reason": "length"}]})

        def close(self):
            pass

    def result(value):
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: value)

    c = JsonClient("http://isolated")
    c.session.close()
    c.session = Session()
    with pytest.raises(
        ValueError, match="context_budget" if kind == "context" else "output_truncation"
    ):
        c.request("system", "request", {"type": "object"}, 384)
    assert bool(completions) == (kind == "truncation")


def test_cloud_gate_requires_export_same_run(tmp_path, monkeypatch):
    from src.monitoring.cloud_pipeline import STAGES, cloud_snapshot

    monkeypatch.delenv("FOODY_PORTABLE", raising=False)
    now = datetime(2026, 11, 29, 12, tzinfo=UTC)
    for stage in STAGES:
        (tmp_path / (stage + ".json")).write_text(
            json.dumps(
                {
                    "status": "SUCCESS",
                    "run_id": "old" if stage == "outbox_export" else "new",
                    "last_success_utc": now.isoformat(),
                }
            )
        )
    assert cloud_snapshot(tmp_path, now=now)["status"] == "DEGRADED"


def test_old_run_metadata_is_potentially_stale_not_automatically_abandoned(tmp_path):
    import sqlite3

    from src.monitoring.system_status import airflow_snapshot

    path = tmp_path / "metadata.db"
    with sqlite3.connect(path) as c:
        c.executescript(
            "CREATE TABLE dag(dag_id TEXT,is_active INTEGER,is_paused INTEGER);CREATE TABLE job(job_type TEXT,state TEXT,latest_heartbeat TEXT);CREATE TABLE dag_run(dag_id TEXT,run_id TEXT,state TEXT,start_date TEXT);CREATE TABLE task_instance(dag_id TEXT,run_id TEXT,state TEXT);"
        )
        c.execute("INSERT INTO dag VALUES ('foody_cloud_incremental',1,1)")
        c.execute("INSERT INTO job VALUES ('SchedulerJob','running','2026-11-29 12:00:00')")
        c.execute(
            "INSERT INTO dag_run VALUES ('foody_cloud_incremental','old','running','2026-11-29 09:00:00')"
        )
    original = path.read_bytes()
    status = airflow_snapshot(path, datetime(2026, 11, 29, 12, 0, 5, tzinfo=UTC))
    assert status["unfinished_run"] == "POTENTIALLY_STALE"
    assert status["active_task_instances"] == 0
    assert path.read_bytes() == original
