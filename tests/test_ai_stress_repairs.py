"""Model-free regression checks for scope resolution and honest presentation."""

from datetime import date
from decimal import Decimal

import pytest

from src.monitoring.ai_timing import capture, stage
from src.sales.compound import kind
from src.sales.cross_router import route_cross
from src.sales.question_scope import explicit_restaurants
from src.sales.semantic_plan import parse_time_scope
from src.sales.vietnamese import rows_text

CAT = [
    {
        "restaurant_id": "7",
        "restaurant_name": "Gà Rán Example Kitchen - Branch",
        "is_live_demo": True,
    }
]


def test_explicit_entity_overrides_selection_and_unknown_id_rejected():
    assert explicit_restaurants("Doanh thu Example Kitchen?", CAT) == ["7"]
    with pytest.raises(ValueError, match="Không tìm thấy"):
        explicit_restaurants("Nhà hàng XYZ999", CAT)
    with pytest.raises(ValueError, match="Không tìm thấy"):
        explicit_restaurants("Nhà hàng 888", CAT)


def test_roman_quarter_and_transition_are_chronological():
    assert parse_time_scope("quý II/2026").periods == ("2026-04", "2026-05", "2026-06")
    assert parse_time_scope("từ tháng 5 sang tháng 6/2026").periods == ("2026-05", "2026-06")


def test_follow_up_preserves_both_entity_and_dates():
    p = route_cross(
        "Vậy review tiêu cực của nhà hàng đó trong cùng tháng thì sao?",
        CAT,
        selected_id="999",
        state={
            "restaurant_scope": ["7"],
            "period_scope": ["2026-04-01", "2026-04-30"],
            "analytics_route": "sales_sql",
        },
        today=date(2026, 11, 23),
    )
    assert p.restaurant_ids == ["7"] and p.start_date == "2026-04-01" and p.end_date == "2026-04-30"
    assert p.requires_sql and not p.requires_retrieval


@pytest.mark.parametrize(
    "q,metric",
    [
        ("Có bao nhiêu review tích cực?", "positive_review_count"),
        ("Tỷ lệ review tiêu cực?", "negative_review_rate"),
    ],
)
def test_sentiment_rate_and_count_are_distinct(q, metric):
    assert route_cross(q, CAT, selected_id="7").metric == metric


def test_compound_detection_is_not_tied_to_evaluation_restaurants_or_dates():
    assert (
        kind("Nhà hàng nào có doanh thu tăng mạnh nhất từ tháng 2 sang tháng 3/2025?", "sales")
        == "growth_ranking"
    )
    assert (
        kind(
            "So sánh doanh thu, số review tiêu cực và rating của Example Kitchen với Another Kitchen.",
            "cross",
        )
        == "restaurant_comparison"
    )


def test_native_units_and_no_raw_metric_alias():
    text = rows_text(
        [
            {
                "negative_review_rate": Decimal(".125"),
                "delivered_revenue": 1234567,
                "rating_10": Decimal("8.25"),
            }
        ]
    )
    assert "12,50%" in text and "1.234.567 đồng" in text and "8,25/10" in text
    assert "delivered_revenue" not in text and "Delivered" not in text


def test_timing_is_request_local_and_records_exceptions():
    @stage("sql_execution")
    def fail():
        raise ValueError("expected")

    with capture() as first:
        with pytest.raises(ValueError):
            fail()
    with capture() as second:
        pass
    assert first["sql_execution"] >= 0 and second == {}
