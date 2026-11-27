"""Real read-only regression for explicit-month ratio fallback scope."""

import os

import pytest


@pytest.mark.skipif(
    not os.getenv("FOODY_TEST_DATABASE_URL"),
    reason="Requires explicit read-only canonical reference DB",
)
@pytest.mark.parametrize(
    "question,metric",
    [
        ("AOV tháng 5/2026 là bao nhiêu?", "aov"),
        ("Tỷ lệ đơn hủy tháng 5/2026 là bao nhiêu?", "cancellation_rate"),
        ("Tỷ lệ hoàn đơn tháng 5/2026 là bao nhiêu?", "refund_rate"),
    ],
)
def test_monthly_ratio_fallback_never_substitutes_all_time(question, metric, monkeypatch):
    import psycopg

    from src.sales.service import sales_answer

    monkeypatch.setenv("TEXT_TO_SQL_ENABLED", "false")
    with psycopg.connect(os.environ["FOODY_TEST_DATABASE_URL"]) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        result = sales_answer(conn, "145", question)
        reference = conn.execute(
            f"SELECT {metric} FROM restaurant_monthly_sales WHERE restaurant_id='145' AND period_start='2026-05-01'"
        ).fetchone()[0]
        facts = (
            result["sql_facts"][0] if isinstance(result["sql_facts"], list) else result["sql_facts"]
        )
        assert facts[metric] == pytest.approx(
            float(reference), abs=0.00005 if metric.endswith("_rate") else 0.005
        )
        assert list(result["query_plan"]["canonical_plan"]["time_scope"]["periods"]) == ["2026-05"]


@pytest.mark.parametrize("facts", [{"aov": "200.25"}, {"average_order_value": "200.25"}])
def test_legacy_and_canonical_aov_aliases_keep_same_benchmark_value(facts):
    from scripts.evaluate_text_to_sql import _correct

    assert _correct("aov_month", [facts], "200.25")
    assert not _correct("aov_month", [facts], "300.25")
