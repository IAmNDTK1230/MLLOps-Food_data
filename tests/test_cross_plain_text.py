"""Plain synthesis accepts equivalent formats while retaining semantic guards."""

from datetime import date

import pytest

from src.sales.cross_plan import (
    CrossAnalysisEvidencePacket,
    CrossAnalyticalPlan,
    Fact,
    RetrievedReview,
)
from src.sales.cross_validation import causal_assertion, validate_text


@pytest.fixture
def packet():
    return CrossAnalysisEvidencePacket(
        question="Sales và review?",
        plan=CrossAnalyticalPlan(
            restaurant_ids=["145", "1803"], start_date=date(2026, 1, 1), end_date=date(2026, 3, 31)
        ),
        restaurant_names={"145": "Starbucks Coffee", "1803": "AZ Tea"},
        sales_metrics=[],
        review_metrics=[],
        aspect_metrics=[],
        trend_metrics=[],
        comparison_metrics=[],
        facts=[
            Fact(
                ref="F1",
                restaurant_id="145",
                period="2026-01-01 → 2026-03-31",
                metric="delivered_revenue",
                label="Revenue",
                value=65000,
                unit="VND",
                display="65.000",
            ),
            Fact(
                ref="F2",
                restaurant_id="145",
                period="2026-01-01 → 2026-03-31",
                metric="negative_rate",
                label="Negative rate",
                value=0.2,
                unit="percent",
                display="20.00%",
            ),
            Fact(
                ref="F3",
                restaurant_id="1803",
                period="2026-01-01 → 2026-03-31",
                metric="negative_rate",
                label="Negative rate",
                value=0.3,
                unit="percent",
                display="30.00%",
            ),
        ],
        retrieved_reviews=[
            RetrievedReview(
                ref="E1",
                review_id="actual",
                restaurant_id="145",
                period="2026-01",
                text="Phục vụ chậm nhưng món ngon.",
            )
        ],
        data_limitations=[],
        source_ids=["canonical"],
    )


@pytest.mark.parametrize(
    "amount", ["65000", "65,000", "65.000", "65 nghìn", "65 ngàn", "0,065 triệu", "0.065 triệu"]
)
def test_money_format_equivalence(packet, amount):
    assert validate_text("Starbucks có doanh thu " + amount + " đồng.", packet)


@pytest.mark.parametrize("amount", ["65001", "65.001", "66 nghìn", "0.066 triệu"])
def test_wrong_values_still_rejected(packet, amount):
    with pytest.raises(ValueError, match="unsupported_number"):
        validate_text("Starbucks có doanh thu " + amount + " đồng.", packet)


def test_aggregate_does_not_require_review_citation(packet):
    assert validate_text("Starbucks có doanh thu 65.000 đồng và tỷ lệ review tiêu cực 20%.", packet)
    assert validate_text("Starbucks có tỷ lệ review tiêu cực 20%, thấp hơn AZ Tea với 30%.", packet)
    assert validate_text("AZ Tea có tỷ lệ review tiêu cực cao hơn Starbucks Coffee.", packet)
    assert validate_text("Starbucks có tỷ lệ review tiêu cực là 20/100.", packet)
    assert validate_text(
        "Tỷ lệ review tiêu cực là 30% cho AZ Tea và 20% cho Starbucks Coffee.", packet
    )
    assert validate_text(
        "Starbucks Coffee và AZ Tea có tỷ lệ review tiêu cực lần lượt là 20% và 30%.", packet
    )
    with pytest.raises(ValueError):
        validate_text("Starbucks có tỷ lệ review tiêu cực 30%.", packet)


def test_review_citation_and_quote_are_verified(packet):
    assert validate_text("Một review ghi “Phục vụ chậm” [E1].", packet)
    for text in [
        "Một review ghi phục vụ chậm.",
        "Một review ghi phục vụ chậm [E9].",
        "Một review ghi “Nhân viên gian lận” [E1].",
    ]:
        with pytest.raises(ValueError):
            validate_text(text, packet)


def test_natural_comparisons_and_rankings(packet):
    assert validate_text("AZ Tea có tỷ lệ review tiêu cực cao nhất, ở mức 30%.", packet)
    for text in [
        "Starbucks có tỷ lệ review tiêu cực cao nhất, ở mức 20%.",
        "Starbucks có tỷ lệ review tiêu cực cao hơn AZ Tea, ở mức 20% so với 30%.",
    ]:
        with pytest.raises(ValueError):
            validate_text(text, packet)


@pytest.mark.parametrize(
    "text",
    [
        "Hai xu hướng xuất hiện cùng thời điểm.",
        "Hai chỉ số có mối liên hệ.",
        "Hai chỉ số có xu hướng đi cùng nhau.",
        "Chưa đủ để kết luận quan hệ nhân quả.",
    ],
)
def test_association_language_allowed(packet, text):
    assert validate_text(text, packet)


@pytest.mark.parametrize(
    "text",
    [
        "Dịch vụ kém gây ra doanh thu giảm.",
        "Doanh thu thấp do giá cao.",
        "Giá cao dẫn đến doanh thu giảm.",
    ],
)
def test_actual_causes_rejected(packet, text):
    with pytest.raises(ValueError, match="unsupported_causal_claim"):
        validate_text(text, packet)


def test_plain_text_required(packet):
    for text in ["", '{"answer":"ok"}', "```json\n{}\n```"]:
        with pytest.raises(ValueError):
            validate_text(text, packet)
    with pytest.raises(ValueError, match="instruction_echo"):
        validate_text("Hệ số rất yếu; không nói xu hướng giống nhau.", packet)
    with pytest.raises(ValueError, match="unsupported_causal_claim"):
        validate_text("Chưa đủ bằng chứng nhưng giá cao khiến doanh thu giảm.", packet)


def test_elliptical_comparisons_are_resolved_and_checked(packet):
    assert validate_text(
        "AZ Tea có tỷ lệ review tiêu cực cao hơn Starbucks Coffee. AZ Tea cũng cao hơn.", packet
    )
    with pytest.raises(ValueError):
        validate_text(
            "AZ Tea có tỷ lệ review tiêu cực cao hơn Starbucks Coffee. Starbucks Coffee cũng cao hơn.",
            packet,
        )
    packet.plan.restaurant_ids.append("2642")
    packet.restaurant_names["2642"] = "Gà Rán Chicken Plus"
    packet.facts.append(
        Fact(
            ref="F4",
            restaurant_id="2642",
            period="2026-01-01 → 2026-03-31",
            metric="negative_rate",
            label="Negative rate",
            value=0.1,
            unit="percent",
            display="10.00%",
        )
    )
    assert validate_text(
        "AZ Tea có tỷ lệ review tiêu cực cao hơn Starbucks Coffee. Gà Rán Chicken Plus có tỷ lệ review tiêu cực thấp hơn cả hai.",
        packet,
    )


def test_denominator_cannot_be_reported_as_negative_count(packet):
    packet.facts.append(
        Fact(
            ref="F4",
            restaurant_id="145",
            period="2026-01-01 → 2026-03-31",
            metric="negative_aspect_mentions",
            label="SERVICE#GENERAL số lượt tiêu cực",
            value=3,
            unit="mentions",
            display="3",
            support=100,
        )
    )
    with pytest.raises(ValueError):
        validate_text("Starbucks có 100 lượt chê dịch vụ.", packet)
    assert validate_text("Starbucks có 3 lượt chê dịch vụ, với mẫu số 100.", packet)


def test_no_invented_trend_or_zero_complaints(packet):
    with pytest.raises(ValueError, match="unsupported_prior_period_comparison"):
        validate_text("Những phàn nàn về dịch vụ giảm so với trước đó.", packet)
    with pytest.raises(ValueError, match="unsupported_zero_claim"):
        validate_text("AZ Tea không có phản hồi tiêu cực về món ăn.", packet)


def test_correct_value_on_wrong_metric_is_rejected(packet):
    packet.facts.append(
        Fact(
            ref="F4",
            restaurant_id="145",
            period="2026-01-01 → 2026-03-31",
            metric="food_quality_positive_rate",
            label="Positive food quality",
            value=0.3,
            unit="percent",
            display="30.00%",
        )
    )
    with pytest.raises(ValueError):
        validate_text("Starbucks có tỷ lệ review tiêu cực 30%.", packet)
    assert validate_text("Starbucks có tỷ lệ đánh giá tích cực về chất lượng món ăn 30%.", packet)


def test_rating_scale_and_near_zero_are_not_fabricated_numbers(packet):
    packet.facts.append(
        Fact(
            ref="F4",
            restaurant_id="145",
            period="2026-01-01 → 2026-03-31",
            metric="average_rating_10",
            label="Rating",
            value=7.56,
            unit="rating/10",
            display="7.56/10",
        )
    )
    packet.facts.append(
        Fact(
            ref="F5",
            restaurant_id="145",
            period="2026-01-01 → 2026-03-31",
            metric="pearson_average_rating_10",
            label="Pearson",
            value=-0.082,
            unit="r",
            display="-0.082",
        )
    )
    assert validate_text(
        "Rating trung bình /10 của Starbucks là 7.56/10. Hệ số tương quan Pearson gần 0, nên chưa thấy liên hệ tuyến tính rõ.",
        packet,
    )
    with pytest.raises(ValueError):
        validate_text("Hệ số tương quan Pearson bằng 0.", packet)
    with pytest.raises(ValueError):
        validate_text("Doanh thu không bị ảnh hưởng bởi phàn nàn về giá.", packet)
    with pytest.raises(ValueError):
        validate_text("Doanh thu không có dấu hiệu bị ảnh hưởng bởi phàn nàn về giá.", packet)
    assert validate_text("Chưa đủ bằng chứng để kết luận giá có ảnh hưởng đến doanh thu.", packet)
    assert not causal_assertion(
        "AZ Tea có tỷ lệ tiêu cực cao nhất, sau đó là Starbucks và cuối cùng là Chicken Plus."
    )
    assert not causal_assertion("Đồ ăn ngon nên tôi quay lại.")
    packet.plan.intent = "association"
    with pytest.raises(ValueError, match="missing_correlation_limitation"):
        validate_text("Doanh thu không giống đánh giá của Starbucks; rating 7.56/10.", packet)


def test_gateway_plain_text_keeps_structured_callers_unchanged():
    from src.llm.gateway import LLMGateway

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [{"message": {"content": self.raw}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

    class Session:
        def post(self, url, **kwargs):
            self.payload = kwargs["json"]
            r = Response()
            r.raw = (
                "Văn xuôi tiếng Việt."
                if "response_format" not in self.payload
                else '{"answer":"JSON caller"}'
            )
            return r

    gateway = LLMGateway.__new__(LLMGateway)
    gateway.session = Session()
    gateway.url = "http://unit-test"
    gateway.monitor = False
    gateway.model_id = "qwen"
    text, usage = gateway.generate_text(system="test", user="test", prompt_version="test")
    assert (
        text == "Văn xuôi tiếng Việt."
        and "response_format" not in gateway.session.payload
        and usage["status"] == "valid_text"
    )
    value, _ = gateway.generate(
        system="test", user="test", response_schema={"type": "object"}, prompt_version="test"
    )
    assert (
        value == {"answer": "JSON caller"}
        and gateway.session.payload["response_format"]["type"] == "json_schema"
    )
