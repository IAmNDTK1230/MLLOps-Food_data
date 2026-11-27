import os
from datetime import date

import pytest

from src.sales.cross_router import route_cross
from src.sales.cross_sql import reference_query, same_results, verify_scope
from src.security.analytical_sql import validate_analytical_sql

CAT = [
    {
        "restaurant_id": "145",
        "restaurant_name": "Starbucks Coffee - Nguyễn Văn Trỗi",
        "is_live_demo": True,
    },
    {"restaurant_id": "1803", "restaurant_name": "AZ Tea", "is_live_demo": True},
    {
        "restaurant_id": "2642",
        "restaurant_name": "Gà Rán Chicken Plus - Tô Ký",
        "is_live_demo": True,
    },
]


def route(q, **kwargs):
    return route_cross(
        q,
        CAT,
        selected_id="145",
        start="2025-01-01",
        end="2026-11-23",
        today=date(2026, 11, 23),
        **kwargs,
    )


@pytest.mark.parametrize(
    "q,dimension,metric",
    [
        ("Tháng nào có nhiều review tiêu cực nhất?", "month", "negative_review_count"),
        ("Nhà hàng nào có nhiều review tiêu cực nhất?", "restaurant", "negative_review_count"),
        ("Which month has the most negative reviews?", "month", "negative_review_count"),
        ("Which restaurant has the highest average rating?", "restaurant", "average_rating_10"),
        ("Review mới nhất nói gì?", "latest", "latest_review"),
        ("Đơn hàng mới nhất là đơn nào?", "latest", "latest_order"),
        ("Tháng 6 nhà hàng 2642 có bao nhiêu review xấu?", "scalar", "negative_review_count"),
        ("What is the cancellation rate?", "scalar", "cancellation_rate"),
    ],
)
def test_requested_dimension_is_preserved(q, dimension, metric):
    p = route(q)
    assert (p.dimension, p.metric) == (dimension, metric)


def test_missing_year_is_resolved_and_reported():
    p = route("Tháng 6 nhà hàng 2642 có bao nhiêu review xấu?")
    assert (
        p.restaurant_ids == ["2642"] and p.start_date == "2026-06-01" and p.end_date == "2026-06-30"
    )
    assert "2026" in p.year_resolution


def test_question_word_nao_does_not_select_restaurant_named_nao():
    cat = CAT + [
        {"restaurant_id": "1831", "restaurant_name": "NÀO - CƠM GÀ MẮM GỪNG", "is_live_demo": False}
    ]
    p = route_cross(
        "Tháng nào có nhiều review tiêu cực nhất?",
        cat,
        selected_id="145",
        start="2026-01-01",
        end="2026-06-30",
        today=date(2026, 11, 23),
    )
    assert p.restaurant_ids == ["145"]


def test_qualitative_rag_does_not_generate_fake_sql():
    p = route("Khách hàng thường phàn nàn điều gì?")
    assert p.route == "review_rag" and not p.requires_sql


def test_comparison_and_follow_up_scopes():
    p = route("So sánh Chicken Plus với nhà hàng 145.")
    assert p.route == "cross_analysis" and set(p.restaurant_ids) == {"145", "2642"}
    state = {
        "restaurant_scope": ["2642"],
        "period_scope": ["2026-06-01", "2026-06-30"],
        "analytics_route": "sales_sql",
        "analytics_dimension": "scalar",
    }
    p = route("What about its negative reviews?", state=state)
    assert (
        p.restaurant_ids == ["2642"]
        and p.start_date == "2026-06-01"
        and p.metric == "negative_review_count"
    )


def test_preserves_existing_eight_case_entry_routes():
    from scripts.evaluate_cross_chat import FOLLOW, QUESTIONS

    for q in QUESTIONS + FOLLOW:
        assert route(q).route == "legacy"


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM ai_cross.orders",
        "SELECT COUNT(*) FROM ai_cross.orders; DROP TABLE fact_order",
        "SELECT pg_read_file('/etc/passwd') FROM ai_cross.orders",
        "SELECT COUNT(*) FROM public.fact_order",
        "WITH q AS (SELECT order_id FROM public.fact_order) SELECT order_id FROM q",
        "SELECT password FROM ai_cross.orders",
        "SELECT * FROM ai_cross.orders",
        "SELECT COUNT(*) INTO secret FROM ai_cross.orders",
        "CALL external_function()",
        "COPY ai_cross.orders TO '/tmp/data'",
        "SELECT COUNT(*) FROM ai_cross.orders FOR UPDATE",
    ],
)
def test_unsafe_sql_is_rejected_before_execution(statement):
    with pytest.raises(ValueError):
        validate_analytical_sql(statement, {"ai_cross.orders": {"order_id", "restaurant_id"}})


def test_safe_select_cte_and_out_of_order_result_shape():
    s, _ = validate_analytical_sql(
        "WITH q AS (SELECT order_id FROM ai_cross.orders) SELECT COUNT(*) AS n FROM q",
        {"ai_cross.orders": {"order_id"}},
    )
    assert "WITH" in s and "LIMIT 100" in s
    assert not same_results(
        [{"restaurant_id": "145", "negative_review_count": 7}],
        [{"period": "2026-06-01", "negative_review_count": 7}],
    )


def test_negative_definition_and_scope_required():
    p = route("Tháng nào có nhiều review tiêu cực nhất?")
    tables = {"orders": "ai_cross.orders", "reviews": "ai_cross.reviews"}
    s = reference_query(p, tables)
    verify_scope(s, p, "postgres", tables)
    with pytest.raises(ValueError):
        verify_scope(s.replace("is_valid_sentiment", "TRUE"), p, "postgres", tables)
    with pytest.raises(ValueError):
        verify_scope(s.replace("2025-01-01", "2024-01-01"), p, "postgres", tables)


@pytest.mark.parametrize(
    "question",
    [
        "Tháng nào có nhiều review tiêu cực nhất?",
        "Nhà hàng nào có doanh thu cao nhưng nhiều review tiêu cực?",
        "What is average order value?",
        "What is the cancellation rate?",
        "Review mới nhất nói gì?",
        "Đơn hàng mới nhất là đơn nào?",
    ],
)
def test_real_analytical_expressions_pass_shared_security_policy(question):
    from src.sales.cross_sql import ORDER_COLUMNS, REVIEW_COLUMNS

    p = route(question)
    tables = {"orders": "ai_cross.orders", "reviews": "ai_cross.reviews"}
    statement = reference_query(p, tables)
    validate_analytical_sql(
        statement, {"ai_cross.orders": ORDER_COLUMNS, "ai_cross.reviews": REVIEW_COLUMNS}
    )


@pytest.mark.skipif(
    not os.getenv("FOODY_AI_DATABASE_URL"),
    reason="Requires provisioned read-only analytical credentials",
)
def test_database_role_rejects_writes_even_with_broken_prompt():
    import psycopg

    with psycopg.connect(os.environ["FOODY_AI_DATABASE_URL"]) as c:
        assert c.execute("SELECT current_user").fetchone()[0] == "foody_ai_readonly"
        assert c.execute("SHOW transaction_read_only").fetchone()[0] == "on"
        assert c.execute("SELECT count(*) FROM ai_cross.orders").fetchone()[0] > 0
        with pytest.raises(psycopg.Error):
            c.execute("DELETE FROM public.fact_order WHERE false")
        c.rollback()


@pytest.mark.skipif(
    not os.getenv("FOODY_AI_DATABASE_URL"), reason="Requires restricted database credentials"
)
def test_invalid_generated_sql_does_not_abort_retry_transaction():
    import psycopg

    from src.sales.cross_sql import analytical_connection, execute

    with analytical_connection("postgres") as (conn, dialect, tables):
        with pytest.raises(psycopg.Error):
            execute(conn, "SELECT missing_column FROM ai_cross.orders LIMIT 1", dialect)
        assert execute(conn, "SELECT COUNT(*) AS n FROM ai_cross.orders", dialect)[0]["n"] > 0


def test_cross_draft_needs_no_sales_specific_metadata():
    from src.sales.cross_sql import CrossSQLDraft

    assert CrossSQLDraft.model_validate({"sql": "SELECT COUNT(*) FROM ai_cross.orders"}).sql
