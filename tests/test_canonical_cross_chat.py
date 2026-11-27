"""Canonical import and grounded conversational Cross Analysis contracts."""

import os
from datetime import date
from decimal import Decimal

import pytest

from src.sales.cross_chat import analyze_chat, causal_assertion, validate_generated
from src.sales.cross_plan import (
    ConversationState,
    CrossAnalysisEvidencePacket,
    CrossAnalyticalPlan,
    Fact,
    RetrievedReview,
    plan_question,
)
from src.sales.cross_repository import association

CAT = [
    {
        "restaurant_id": "145",
        "restaurant_name": "Starbucks Coffee - Nguyễn Văn Trỗi",
        "is_live_demo": True,
    },
    {"restaurant_id": "1803", "restaurant_name": "AZ Tea - Đặng Văn Ngữ", "is_live_demo": True},
    {
        "restaurant_id": "2642",
        "restaurant_name": "Gà Rán Chicken Plus - Tô Ký",
        "is_live_demo": True,
    },
    {"restaurant_id": "2026", "restaurant_name": "Other Restaurant", "is_live_demo": False},
]


def test_explicit_scope_overrides_ui_and_year_is_not_restaurant_id():
    p = plan_question(
        "So sánh Food Quality của Starbucks và Chicken Plus trong quý 1 năm 2026.",
        CAT,
        selected_id="1803",
        start="2025-01-01",
        end="2026-06-30",
        today=date(2026, 11, 21),
    )
    assert (
        p.restaurant_ids == ["145", "2642"]
        and p.start_date == date(2026, 1, 1)
        and p.end_date == date(2026, 3, 31)
    )
    assert p.aspects == ["FOOD#QUALITY"]


def test_followups_keep_structured_scope():
    p = plan_question("So sánh 3 quán trong quý 1 năm 2026.", CAT, today=date(2026, 11, 21))
    state = ConversationState(
        restaurant_scope=p.restaurant_ids,
        period_scope=[str(p.start_date), str(p.end_date)],
        previous_intent=p.intent,
    )
    follow = plan_question(
        "Còn riêng review tiêu cực thì sao?",
        CAT,
        state=state.model_dump(),
        today=date(2026, 11, 21),
    )
    third = plan_question(
        "Chủ yếu họ chê vấn đề gì?", CAT, state=state.model_dump(), today=date(2026, 11, 21)
    )
    assert follow.restaurant_ids == p.restaurant_ids and follow.start_date == p.start_date
    assert third.intent == "aspect_ranking" and third.end_date == p.end_date
    assert "negative_rate" in follow.metrics


@pytest.mark.parametrize(
    "question,intent,aspect",
    [
        (
            "Doanh thu và đánh giá của Starbucks có xu hướng giống nhau trong nửa đầu 2026 không?",
            "association",
            None,
        ),
        (
            "Những tháng Chicken Plus có nhiều phàn nàn về giá thì doanh thu thế nào?",
            "complaint_periods",
            "FOOD#PRICES",
        ),
        ("Tại sao tháng có doanh thu thấp nhất của AZ Tea lại như vậy?", "lowest_period", None),
    ],
)
def test_dynamic_grammar(question, intent, aspect):
    p = plan_question(
        question,
        CAT,
        selected_id="145",
        start="2025-01-01",
        end="2026-06-30",
        today=date(2026, 11, 21),
    )
    assert p.intent == intent
    if aspect:
        assert aspect in p.aspects
    if "đánh giá" in question:
        assert not p.aspects and p.start_date == date(2026, 1, 1)


def test_correlation_limits_and_descriptive_result():
    assert association([(1, 2), (2, 3)])["pearson_r"] is None
    assert association([(1, 3), (2, 3), (3, 3)])["pearson_r"] is None
    assert association([(1, 2), (2, 4), (3, 6)])["pearson_r"] == pytest.approx(1)


@pytest.fixture
def packet():
    plan = CrossAnalyticalPlan(
        restaurant_ids=["145"], start_date=date(2026, 1, 1), end_date=date(2026, 1, 31)
    )
    return CrossAnalysisEvidencePacket(
        question="Sales và Review?",
        plan=plan,
        restaurant_names={"145": "Starbucks Coffee"},
        sales_metrics=[{"delivered_revenue": 1000000}],
        review_metrics=[{"negative_rate": 0.2}],
        aspect_metrics=[],
        trend_metrics=[],
        comparison_metrics=[],
        facts=[
            Fact(
                ref="F1",
                restaurant_id="145",
                period="2026-01",
                metric="delivered_revenue",
                label="Doanh thu Delivered",
                value=1000000,
                unit="VND",
                display="1.000.000",
            ),
            Fact(
                ref="F2",
                restaurant_id="145",
                period="2026-01",
                metric="negative_rate",
                label="Tỷ lệ tiêu cực",
                value=0.2,
                unit="percent",
                display="20.00%",
                support=100,
            ),
        ],
        retrieved_reviews=[
            RetrievedReview(
                ref="E1",
                review_id="actual-review",
                restaurant_id="145",
                period="2026-01",
                text="Đồ ăn ngon nhưng phục vụ chậm.",
                aspects=[{"aspect": "SERVICE#GENERAL", "sentiment": "negative"}],
            )
        ],
        data_limitations=["Quan sát không chứng minh nguyên nhân."],
        source_ids=["fact_order", "fact_review_v2"],
    )


def draft(text):
    return {"paragraphs": [{"text": text, "fact_refs": ["F1", "F2"], "review_refs": ["E1"]}]}


def test_generated_answer_numbers_and_citations(packet):
    text = "Starbucks có doanh thu 1.000.000 VND [F1], tỷ lệ review tiêu cực 20.00% [F2]. Một review ghi “phục vụ chậm” [E1]."
    assert validate_generated(draft(text), packet) == text


def test_rejects_reversed_comparison_with_real_numbers(packet):
    packet.facts.append(
        Fact(
            ref="F3",
            restaurant_id="145",
            period="2026-01",
            metric="negative_rate",
            label="Negative rate",
            value=0.3,
            unit="percent",
            display="30.00%",
        )
    )
    raw = {
        "text": "Tỷ lệ tiêu cực thấp hơn (30.00% so với 20.00%) [F2] [F3]. Có phản hồi [E1].",
        "fact_refs": ["F2", "F3"],
        "review_refs": ["E1"],
    }
    with pytest.raises(ValueError, match="reversed_numeric_comparison"):
        validate_generated(raw, packet)


def test_citation_renderer_does_not_bypass_grounding(packet):
    from src.sales.cross_chat import render_declared_citations

    raw = {
        "text": "Doanh thu 1.000.000 VND, tỷ lệ tiêu cực 20.00%; khách nhắc phục vụ chậm.",
        "fact_refs": ["F1", "F2"],
        "review_refs": ["E1"],
    }
    assert "[E1]" in validate_generated(render_declared_citations(raw), packet)
    raw["fact_refs"] = ["F99"]
    with pytest.raises(ValueError):
        validate_generated(render_declared_citations(raw), packet)
    raw = {
        "text": "Doanh thu 1.000.000 VND [F1], tỷ lệ 20% [F2], review [E99, E1].",
        "fact_refs": ["F1", "F2"],
        "review_refs": ["E1"],
    }
    with pytest.raises(ValueError):
        validate_generated(render_declared_citations(raw), packet)


def test_zero_complaints_cannot_be_reported_as_complaint_months(packet):
    packet.plan.intent = "complaint_periods"
    packet.facts.append(
        Fact(
            ref="F3",
            restaurant_id="145",
            period="2026-01",
            metric="price_negative_count",
            label="Negative price mentions",
            value=0,
            unit="mentions",
            display="0",
        )
    )
    raw = {
        "text": "Doanh thu 1.000.000 VND [F1] trong tháng có nhiều phàn nàn về giá, review [E1].",
        "fact_refs": ["F1"],
        "review_refs": ["E1"],
    }
    with pytest.raises(ValueError, match="invented_complaint_months"):
        validate_generated(raw, packet)


def test_near_zero_correlation_cannot_prove_same_trend(packet):
    packet.facts.append(
        Fact(
            ref="F3",
            restaurant_id="145",
            period="2026-01",
            metric="pearson_average_rating_10",
            label="Pearson",
            value=-0.082,
            unit="r",
            display="-0.082",
        )
    )
    raw = {
        "text": "Hai chỉ số có xu hướng tương đồng, tương quan -0.082 [F3], doanh thu 1.000.000 [F1], review [E1].",
        "fact_refs": ["F1", "F3"],
        "review_refs": ["E1"],
    }
    with pytest.raises(ValueError, match="weak_correlation_overstated"):
        validate_generated(raw, packet)


@pytest.mark.parametrize(
    "text",
    [
        "Doanh thu 9.999.999 VND [F1], review tiêu cực 20% [F2] [E1].",
        "Doanh thu 1.000.000 VND [F1], tỷ lệ 20% [F2], có review [E99].",
        "Dịch vụ kém khiến doanh thu giảm còn 1.000.000 VND [F1], review 20% [F2] [E1].",
        "Review ghi “Nhân viên đòi tiền” [E1], doanh thu 1.000.000 VND [F1], tỷ lệ 20% [F2].",
    ],
)
def test_rejects_invented_numbers_refs_causes_and_quotes(packet, text):
    with pytest.raises(ValueError):
        validate_generated(draft(text), packet)


def test_negated_causal_limitation_allowed():
    assert not causal_assertion("Chưa đủ bằng chứng để xác định nguyên nhân của biến động này.")
    assert causal_assertion("Giá cao là nguyên nhân làm doanh thu giảm.")
    assert causal_assertion("Doanh thu thấp do giá cao.")
    assert not causal_assertion(
        "Khách ghi “giá cao khiến tôi không quay lại”. Chưa đủ bằng chứng xác định nguyên nhân doanh thu."
    )


def test_qwen_path_and_forced_fallback_are_distinct(monkeypatch, packet):
    import src.sales.cross_chat as chat

    monkeypatch.setattr(chat, "catalog", lambda _: CAT)
    monkeypatch.setattr(chat, "build_packet", lambda *_: packet)
    monkeypatch.setattr("src.rag.monitoring.record", lambda *_, **__: None)

    class Gateway:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def generate_text(self, **_):
            return "Doanh thu 1.000.000 VND, tỷ lệ review tiêu cực 20.00%.", {
                "input_tokens": 10,
                "output_tokens": 20,
            }

    from src.monitoring.metrics import (
        CROSS_CHAT_FALLBACK,
        CROSS_CHAT_GENERATED,
        CROSS_CHAT_VALIDATION_FAILURES,
    )

    before = [
        x._value.get()
        for x in [CROSS_CHAT_GENERATED, CROSS_CHAT_FALLBACK, CROSS_CHAT_VALIDATION_FAILURES]
    ]
    generated = analyze_chat(
        None, "So sánh Starbucks", start="2026-01-01", end="2026-01-31", gateway_factory=Gateway
    )
    fallback = analyze_chat(
        None,
        "So sánh Starbucks",
        start="2026-01-01",
        end="2026-01-31",
        gateway_factory=Gateway,
        force_validation_failure=True,
    )
    assert (
        generated["answer_mode"] == "QWEN_GENERATED"
        and fallback["answer_mode"] == "GROUNDED_FALLBACK"
    )
    assert len(fallback["validation"]["attempts"]) == 2 and "1.000.000" in fallback["answer"]
    assert (
        CROSS_CHAT_GENERATED._value.get() == before[0] + 1
        and CROSS_CHAT_FALLBACK._value.get() == before[1] + 1
        and CROSS_CHAT_VALIDATION_FAILURES._value.get() == before[2] + 2
    )


@pytest.mark.skipif(
    not os.getenv("FOODY_TEST_DATABASE_URL"),
    reason="Requires explicit canonical DB; always rolls back",
)
def test_sales_review_import_idempotency_collision_and_raw_text(monkeypatch):
    import uuid

    import psycopg

    import src.canonical.paired_import as imp

    monkeypatch.setattr(imp, "DATASET", "test_paired_" + uuid.uuid4().hex)
    with psycopg.connect(os.environ["FOODY_TEST_DATABASE_URL"]) as conn:
        original = conn.execute(
            "SELECT restaurant_id,date_key,sales_amount,order_status FROM fact_order WHERE order_id='5859075'"
        ).fetchone()
        fresh = "TEST-PAIR-" + uuid.uuid4().hex
        sales = [
            {
                "order_id": oid,
                "restaurant_id": "145",
                "order_status": "Delivered",
                "_date": date(2026, 1, 1),
                "_date_key": 20260101,
                "_amount": Decimal("65000"),
                "_hash": "test",
                "order_date": "01/01/2026",
            }
            for oid in ["5859075", fresh]
        ]
        raw = "  Đồ ăn ngon\nnhưng phục vụ chậm.  "
        reviews = [
            {
                "order_id": oid,
                "RestaurantID": "145",
                "_date": date(2026, 1, 1),
                "_date_key": 20260101,
                "_rating": Decimal("8"),
                "Comment": raw,
                "_hash": "test",
                "Address": "Test",
                "Review Time": "01/01/2026",
            }
            for oid in ["5859075", fresh]
        ]
        report, mapping = imp.audit(conn, sales, reviews)
        assert report["raw_order_id_collisions"] == 1
        imp.apply(conn, sales, reviews, report, mapping)
        again, newmapping = imp.audit(conn, sales, reviews)
        assert again["sales"] == {"new": 0, "existing": 2, "conflicting": 0}
        assert again["reviews"] == {"new": 0, "existing": 2, "conflicting": 0}
        imp.apply(conn, sales, reviews, again, newmapping)
        assert mapping == newmapping
        assert (
            conn.execute(
                "SELECT review_text FROM fact_review_v2 WHERE review_id=%s", (mapping["5859075"],)
            ).fetchone()[0]
            == raw
        )
        assert (
            conn.execute(
                "SELECT restaurant_id,date_key,sales_amount,order_status FROM fact_order WHERE order_id='5859075'"
            ).fetchone()
            == original
        )
        conn.rollback()


@pytest.mark.skipif(
    not os.getenv("FOODY_TEST_DATABASE_URL"), reason="Requires explicit canonical DB; read only"
)
def test_real_packet_totals_evidence_and_forced_failure(monkeypatch):
    import psycopg

    from src.sales.cross_chat import grounded_fallback
    from src.sales.cross_repository import build_packet, catalog

    with psycopg.connect(os.environ["FOODY_TEST_DATABASE_URL"]) as conn:
        plan = plan_question(
            "So sánh doanh thu và review Starbucks trong quý 1 năm 2026.",
            catalog(conn),
            today=date(2026, 11, 21),
        )
        packet = build_packet(conn, plan, "Sales và Review Starbucks")
        expected = conn.execute(
            "SELECT sum(o.total_amount) FROM fact_order o JOIN dim_date d USING(date_key) WHERE o.restaurant_id='145' AND upper(o.order_status)='DELIVERED' AND d.calendar_date BETWEEN '2026-01-01' AND '2026-03-31'"
        ).fetchone()[0]
        assert next(f.value for f in packet.facts if f.metric == "delivered_revenue") == float(
            expected
        )
        for evidence in packet.retrieved_reviews:
            row = conn.execute(
                "SELECT restaurant_id,review_date,review_text FROM canonical_review_enrichment WHERE review_id=%s",
                (evidence.review_id,),
            ).fetchone()
            assert (
                row[0] == "145"
                and plan.start_date <= row[1] <= plan.end_date
                and row[2].startswith(evidence.text)
            )

        class InvalidGateway:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def generate_text(self, **_):
                return "Invalid [F999]", {}

        result = analyze_chat(
            conn,
            "So sánh doanh thu và review Starbucks trong quý 1 năm 2026.",
            gateway_factory=InvalidGateway,
            force_validation_failure=True,
        )
        assert (
            result["answer_mode"] == "GROUNDED_FALLBACK"
            and len(result["validation"]["attempts"]) == 2
        )
        assert result["answer"] == grounded_fallback(packet)
