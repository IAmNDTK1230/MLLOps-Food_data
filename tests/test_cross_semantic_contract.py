"""Meaning-preserving semantic validation and pure canonical evidence derivation."""

import copy
from datetime import date

import pytest

from src.sales.cross_evidence import enrich_packet, near_zero, policy
from src.sales.cross_plan import CrossAnalysisEvidencePacket, CrossAnalyticalPlan, Fact
from src.sales.cross_validation import (  # Compatibility export; preserve the original module namespace.
    causal_assertion as causal_assertion,
)
from src.sales.cross_validation import validate_text


def base(ids=("145",), question="Sales and Review", intent="comparison", aspects=(), why=False):
    names = {"145": "Starbucks Coffee", "2642": "Gà Rán Chicken Plus"}
    return CrossAnalysisEvidencePacket(
        question=question,
        plan=CrossAnalyticalPlan(
            restaurant_ids=list(ids),
            start_date=date(2026, 1, 1),
            end_date=date(2026, 2, 28),
            intent=intent,
            aspects=list(aspects),
            asks_why=why,
        ),
        restaurant_names={i: names[i] for i in ids},
        sales_metrics=[],
        review_metrics=[],
        aspect_metrics=[],
        trend_metrics=[],
        comparison_metrics=[],
        facts=[],
        retrieved_reviews=[],
        data_limitations=[],
        source_ids=["canonical"],
    )


@pytest.fixture
def corr():
    p = base(intent="association")
    p.facts = [
        Fact(
            ref="F1",
            restaurant_id="145",
            period="2026-01-01 → 2026-02-28",
            metric="pearson_average_rating_10",
            label="Pearson",
            value=-0.082,
            unit="r",
            display="-0.082",
        )
    ]
    return p


@pytest.mark.parametrize(
    "phrase",
    [
        "gần 0",
        "gần bằng 0",
        "xấp xỉ 0",
        "gần như bằng 0",
        "rất thấp",
        "gần như không có tương quan",
        "gần bằng zero",
        "gần như bằng không",
        "gần như không có mối liên quan tuyến tính",
    ],
)
def test_near_zero_wording_uses_verified_magnitude(corr, phrase):
    assert validate_text("Hệ số tương quan " + phrase + ".", corr)
    corr.facts[0].value = 0.8
    with pytest.raises(ValueError, match="unsupported_near_zero"):
        validate_text("Hệ số tương quan " + phrase + ".", corr)


def test_near_zero_boundary_and_literal_zero(corr):
    eps = policy()["near_zero_correlation_epsilon"]
    assert eps == 0.1 and near_zero(eps) and not near_zero(eps + 0.00001)
    with pytest.raises(ValueError):
        validate_text("Hệ số Pearson bằng 0.", corr)


@pytest.mark.parametrize(
    "prefix",
    ["Trong tháng có nhiều phàn nàn về giá", "Trong tháng Chicken Plus có nhiều phàn nàn về giá"],
)
def test_zero_complaints_cannot_become_an_observed_month(prefix):
    p = base(("2642",), intent="complaint_periods")
    p.facts = [
        Fact(
            ref="F1",
            restaurant_id="2642",
            period="2026-01-01 → 2026-02-28",
            metric="price_negative_count",
            label="Price complaints",
            value=0,
            unit="mentions",
            display="0",
        )
    ]
    with pytest.raises(ValueError, match="invented_complaint_months"):
        validate_text(
            prefix + ", doanh thu vẫn tốt. Không có tháng nào được ghi nhận có phàn nàn về giá.", p
        )


@pytest.fixture
def comparison():
    p = base(
        ("145", "2642"), question="So sánh Food Quality và doanh thu.", aspects=("FOOD#QUALITY",)
    )
    period = "2026-01-01 → 2026-02-28"
    for rid, revenue in [("145", 65000), ("2642", 70000)]:
        p.facts.append(
            Fact(
                ref="F" + str(len(p.facts) + 1),
                restaurant_id=rid,
                period=period,
                metric="delivered_revenue",
                label="Revenue",
                value=revenue,
                unit="VND",
                display=f"{revenue:,}".replace(",", "."),
            )
        )
    p.aspect_metrics = [
        {
            "restaurant_id": "145",
            "period": date(2026, 1, 1),
            "aspect": "FOOD#QUALITY",
            "mentions": 10,
            "positive_count": 6,
            "negative_count": 2,
        },
        {
            "restaurant_id": "2642",
            "period": date(2026, 1, 1),
            "aspect": "FOOD#QUALITY",
            "mentions": 10,
            "positive_count": 7,
            "negative_count": 1,
        },
    ]
    enrich_packet(p)
    p.required_domains = []
    return p


@pytest.mark.parametrize("word", ["cao hơn", "nhỉnh hơn", "lớn hơn", "tốt hơn"])
def test_safe_comparison_synonyms_and_reversal(comparison, word):
    assert validate_text("Chicken Plus có doanh thu " + word + " Starbucks Coffee.", comparison)
    with pytest.raises(ValueError, match="reversed_numeric_comparison"):
        validate_text("Starbucks Coffee có doanh thu " + word + " Chicken Plus.", comparison)


def test_positive_rate_synonym_and_value_order(comparison):
    assert validate_text(
        "Chicken Plus được đánh giá Food Quality tích cực hơn Starbucks Coffee.", comparison
    )
    assert validate_text(
        "Chicken Plus có tỷ lệ Food Quality tích cực cao hơn Starbucks Coffee (70% vs 60%).",
        comparison,
    )
    assert validate_text(
        "Starbucks Coffee có doanh thu thấp hơn Chicken Plus. Chicken Plus có tỷ lệ Food Quality tích cực cao hơn Starbucks Coffee (70% vs 60%).",
        comparison,
    )
    with pytest.raises(ValueError):
        validate_text(
            "Starbucks Coffee có tỷ lệ Food Quality tích cực cao hơn Chicken Plus (60% vs 70%).",
            comparison,
        )


def test_approximate_comparison_needs_configured_tolerance(comparison):
    with pytest.raises(ValueError):
        validate_text("Doanh thu Starbucks Coffee tương đương Chicken Plus.", comparison)
    comparison.facts[0].value = 69900
    comparison.facts[0].display = "69.900"
    comparison.comparison_facts = []
    assert validate_text("Doanh thu Starbucks Coffee gần bằng Chicken Plus.", comparison)


def test_food_quality_neutral_and_mentioned_are_derived(comparison):
    rows = {r["restaurant_id"]: r for r in comparison.food_quality_facts}
    assert rows["145"]["neutral_rate"] == 0.2 and rows["145"]["mentioned_count"] == 10
    assert rows["2642"]["positive_rate"] == 0.7 and rows["2642"]["negative_rate"] == 0.1
    assert comparison.comparison_facts and all(
        "left_fact_ref" in r for r in comparison.comparison_facts
    )


def test_sales_and_review_coverage_are_semantic(comparison):
    comparison.required_domains = ["sales", "review"]
    with pytest.raises(ValueError, match="missing_sales_detail"):
        validate_text("Chicken Plus có tỷ lệ Food Quality tích cực 70%.", comparison)
    with pytest.raises(ValueError, match="missing_review_detail"):
        validate_text("Chicken Plus có doanh thu 70.000 đồng.", comparison)
    assert validate_text(
        "Chicken Plus đạt doanh thu 70.000 đồng, với tỷ lệ Food Quality tích cực 70%.", comparison
    )
    assert validate_text(
        "Chicken Plus có doanh thu cao hơn Starbucks Coffee và có tỷ lệ Food Quality tích cực cao hơn.",
        comparison,
    )
    assert validate_text(
        "Chicken Plus không chỉ có doanh thu cao hơn Starbucks Coffee mà còn có tỷ lệ Food Quality tích cực cao hơn.",
        comparison,
    )
    assert validate_text(
        "Starbucks Coffee có doanh thu 65.000 đồng và tỷ lệ Food Quality tích cực 60%, trong khi Chicken Plus có tỷ lệ tích cực cao hơn nhiều với 70%.",
        comparison,
    )
    with pytest.raises(ValueError, match="reversed_numeric_comparison"):
        validate_text(
            "Chicken Plus có doanh thu cao hơn Starbucks Coffee và tỷ lệ Food Quality tích cực thấp hơn.",
            comparison,
        )
    assert validate_text(
        "Chicken Plus có tỷ lệ Food Quality tích cực 70%, cao hơn Starbucks Coffee nhưng Starbucks Coffee có doanh thu thấp hơn Chicken Plus.",
        comparison,
    )


@pytest.fixture
def why():
    p = base(question="Tại sao tháng doanh thu thấp nhất?", intent="lowest_period", why=True)
    p.sales_metrics = [
        {
            "restaurant_id": "145",
            "period": date(2026, m, 1),
            "orders": 10 if m == 1 else 8,
            "delivered_orders": 7 if m == 1 else 5,
            "delivered_revenue": 100 if m == 1 else 80,
            "cancelled_orders": 2,
            "refunded_orders": 1,
        }
        for m in [1, 2]
    ]
    p.review_metrics = [
        {
            "restaurant_id": "145",
            "period": date(2026, m, 1),
            "average_rating_10": 8 if m == 1 else 6,
            "review_count": 5,
            "valid_absa_count": 5,
            "negative_count": 1 if m == 1 else 2,
        }
        for m in [1, 2]
    ]
    enrich_packet(p)
    return p


def test_why_packet_has_no_cause_and_selected_month_observations(why):
    w = why.why_evidence[0]
    assert (
        w["lowest_revenue_month"] == "2026-02"
        and w["revenue_amount"] == 80
        and w["order_count"] == 8
    )
    assert (
        w["average_rating_10"] == 6
        and w["negative_review_rate"] == 0.4
        and w["cancelled_orders"] == 2
        and w["refunded_orders"] == 1
    )
    assert (
        w["cause_available"] is False
        and why.cause_available is False
        and why.temporal_comparisons == []
    )


@pytest.mark.parametrize(
    "limitation",
    [
        "Nguyên nhân chưa được xác định.",
        "Chưa đủ dữ liệu để xác định nguyên nhân.",
        "Các quan sát cùng kỳ không chứng minh quan hệ nhân quả.",
        "Không có nguyên nhân rõ ràng từ các quan sát này.",
        "Không có nguyên nhân xác định được từ các quan sát này.",
    ],
)
def test_natural_noncausal_why_word_order(why, limitation):
    assert validate_text(
        "Tháng 2 năm 2026, Starbucks có doanh thu 80 đồng và tỷ lệ review tiêu cực 40%. "
        + limitation,
        why,
    )


@pytest.mark.parametrize(
    "bad",
    [
        "Giá cao gây ra doanh thu thấp.",
        "Doanh thu không bị ảnh hưởng bởi đánh giá.",
        "Có thể do cạnh tranh.",
        "Chưa rõ nguyên nhân, nhưng giá cao khiến doanh thu giảm.",
    ],
)
def test_why_rejects_positive_and_negative_causal_invention(why, bad):
    with pytest.raises(ValueError):
        validate_text("Starbucks có doanh thu 80 đồng và tỷ lệ review tiêu cực 40%. " + bad, why)


@pytest.mark.parametrize(
    "phrase",
    ["giảm so với tháng trước", "tăng so với tháng trước", "thấp hơn kỳ trước", "cao hơn kỳ trước"],
)
def test_unprovided_previous_period_is_prohibited(why, phrase):
    with pytest.raises(ValueError, match="unsupported_prior_period"):
        validate_text("Doanh thu tháng 2 của Starbucks " + phrase + ".", why)


def test_explicit_previous_period_contract_allows_only_right_direction(why):
    why.temporal_comparisons = [
        {
            "restaurant_id": "145",
            "metric": "delivered_revenue",
            "period": "2026-02-01",
            "previous_period": "2026-01-01",
            "previous_period_value": 100,
            "current_period_value": 80,
            "verified_change_pct": -0.2,
            "direction": "LOWER",
        }
    ]
    assert validate_text(
        "Doanh thu Starbucks tháng 2 là 80 đồng, giảm so với tháng trước; tỷ lệ review tiêu cực 40%. Nguyên nhân chưa được xác định.",
        why,
    )
    with pytest.raises(ValueError, match="reversed_temporal"):
        validate_text("Doanh thu tháng 2 tăng so với tháng trước.", why)


def test_wrong_lowest_month_cannot_pass(why):
    with pytest.raises(ValueError, match="wrong_lowest"):
        validate_text(
            "Tháng 1 năm 2026 có doanh thu thấp nhất, đạt 80 đồng; tỷ lệ review tiêu cực 40%. Nguyên nhân chưa được xác định.",
            why,
        )
    assert validate_text(
        "Trong tháng 2/2026, Starbucks ghi nhận doanh thu thấp nhất với 80 đồng; tỷ lệ review tiêu cực 40%. Nguyên nhân chưa được xác định.",
        why,
    )
    assert validate_text(
        "Trong tháng 2026-02, Starbucks ghi nhận doanh thu thấp nhất với 80 đồng; tỷ lệ review tiêu cực 40%. Nguyên nhân chưa được xác định.",
        why,
    )


def test_no_style_or_punctuation_contract(comparison):
    comparison.required_domains = ["sales", "review"]
    assert validate_text(
        "Kết luận: Chicken Plus có doanh thu 70.000 đồng; Food Quality tích cực ở mức 70%.",
        comparison,
    )


def test_trends_are_computed_and_idempotent(why):
    p = copy.deepcopy(why)
    p.plan.intent = "association"
    p.plan.asks_why = False
    p.question = "Doanh thu và đánh giá có cùng xu hướng?"
    p.facts = []
    p.trend_metrics = [{"restaurant_id": "145", "y": "average_rating_10", "pearson_r": None}]
    enrich_packet(p)
    t = p.trend_facts[0]
    assert (
        t["same_direction_months"] == 1
        and t["opposite_direction_months"] == 0
        and t["movement_intervals"] == 1
    )
    assert t["revenue_trend"] == "DOWN" and t["rating_trend"] == "DOWN"
    assert p.temporal_comparisons[0]["previous_period_value"] == 100
    before = p.model_dump(mode="json")
    enrich_packet(p)
    assert p.model_dump(mode="json") == before
    assert validate_text("Doanh thu giảm, trong khi điểm đánh giá trung bình giảm.", p)
    p.required_domains = []
    assert validate_text("Có 1 trong 1 khoảng chuyển tháng cùng hướng.", p)
    with pytest.raises(ValueError, match="reversed_direction_agreement"):
        validate_text("Có 1 trong 1 khoảng chuyển tháng ngược hướng.", p)
    with pytest.raises(ValueError, match="contradictory_direction"):
        validate_text("Cùng hướng (doanh thu giảm, đánh giá tăng).", p)
    p.trend_facts[0]["movements"].append({"revenue_direction": 1, "rating_direction": 1})
    with pytest.raises(ValueError, match="unsupported_monotonic"):
        validate_text("Doanh thu giảm dần.", p)
