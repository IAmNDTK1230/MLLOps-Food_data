"""Read-only independent raw-row audit of live Cross Analysis acceptance packets."""

import calendar
import json
import math
import statistics
from datetime import date
from pathlib import Path

from src.sales.cross_plan import CrossAnalysisEvidencePacket
from src.sales.cross_validation import validate_text
from src.warehouse.loader import connection

GROUPS = {
    "service": {"SERVICE#GENERAL"},
    "price": {"FOOD#PRICES", "DRINKS#PRICES", "RESTAURANT#PRICES"},
    "food_quality": {"FOOD#QUALITY"},
}


def expected(metric, orders, reviews, aspects):
    delivered = [r for r in orders if r[3].upper() == "DELIVERED"]
    valid = [r for r in reviews if r[5] and r[4] in {"POSITIVE", "NEGATIVE", "NEUTRAL"}]
    if metric == "delivered_revenue":
        return sum(float(r[2]) for r in delivered)
    if metric == "delivered_orders":
        return len(delivered)
    if metric == "orders":
        return len(orders)
    if metric == "cancelled_orders":
        return sum(r[3].upper() == "CANCELLED" for r in orders)
    if metric == "refunded_orders":
        return sum(r[3].upper() == "REFUNDED" for r in orders)
    if metric == "review_count":
        return len(reviews)
    if metric == "average_rating_10":
        return statistics.mean(
            float(r[2]) * (2 if r[3] == "live_web" else 1) for r in reviews if r[2] is not None
        )
    if metric == "negative_rate":
        return sum(r[4] == "NEGATIVE" for r in valid) / len(valid) if valid else None
    for group, native in GROUPS.items():
        subset = [r for r in aspects if r[2] in native]
        if metric == group + "_negative_count":
            return sum(r[3] == "negative" for r in subset)
        if metric == group + "_mentions":
            return len(subset)
        for sentiment in ["negative", "positive", "neutral"]:
            if metric == group + "_" + sentiment + "_rate":
                return sum(r[3] == sentiment for r in subset) / len(subset) if subset else None
    raise AssertionError("Unhandled metric " + metric)


def main():
    results = []
    cache = {}
    with connection() as conn:
        for case in ["Q1", "Q2", "Q3", "Q4", "Q5", "followup_1", "followup_2", "followup_3"]:
            path = Path("reports/cross_chat") / (
                case + "_result.json" if case.startswith("Q") else case + ".json"
            )
            result = json.loads(path.read_text(encoding="utf-8"))
            packet = CrossAnalysisEvidencePacket.model_validate(result["evidence_packet"])
            plan = packet.plan
            key = (tuple(plan.restaurant_ids), plan.start_date, plan.end_date)
            if key not in cache:
                args = (plan.restaurant_ids, plan.start_date, plan.end_date)
                orders = conn.execute(
                    "SELECT restaurant_id,calendar_date,total_amount,order_status FROM fact_order JOIN dim_date USING(date_key) WHERE restaurant_id=ANY(%s) AND calendar_date BETWEEN %s AND %s",
                    args,
                ).fetchall()
                reviews = conn.execute(
                    "SELECT restaurant_id,calendar_date,rating,source,overall_sentiment,absa_model_version FROM fact_review_v2 JOIN dim_date USING(date_key) WHERE restaurant_id=ANY(%s) AND calendar_date BETWEEN %s AND %s",
                    args,
                ).fetchall()
                aspects = conn.execute(
                    "SELECT r.restaurant_id,d.calendar_date,a.aspect,a.sentiment FROM fact_review_aspect a JOIN fact_review_v2 r ON r.review_id=a.review_id AND r.absa_model_version=a.model_version JOIN dim_date d ON d.date_key=r.date_key WHERE r.restaurant_id=ANY(%s) AND d.calendar_date BETWEEN %s AND %s AND r.relevance_label IS DISTINCT FROM 'NOT_RELEVANT'",
                    args,
                ).fetchall()
                cache[key] = (orders, reviews, aspects)
            orders, reviews, aspects = cache[key]
            for fact in packet.facts:
                first, last = plan.start_date, plan.end_date
                if "→" not in fact.period:
                    first = date.fromisoformat(fact.period)
                    last = (
                        first
                        if plan.grouping == "daily"
                        else first.replace(day=calendar.monthrange(first.year, first.month)[1])
                    )
                    first = max(first, plan.start_date)
                    last = min(last, plan.end_date)

                def subset(data, fact=fact, first=first, last=last):
                    return [r for r in data if r[0] == fact.restaurant_id and first <= r[1] <= last]

                if fact.metric.startswith("pearson_"):
                    ymetric = fact.metric.removeprefix("pearson_")
                    pairs = []
                    for month in sorted({r[1].replace(day=1) for r in subset(orders)}):
                        os = [r for r in subset(orders) if r[1].replace(day=1) == month]
                        rs = [r for r in subset(reviews) if r[1].replace(day=1) == month]
                        y = expected(ymetric, os, rs, []) if rs else None
                        if y is not None:
                            pairs.append((expected("delivered_revenue", os, rs, []), y))
                    value = statistics.correlation([r[0] for r in pairs], [r[1] for r in pairs])
                    assert fact.support == len(pairs)
                elif fact.metric in {
                    "same_direction_months",
                    "opposite_direction_months",
                    "movement_intervals",
                }:
                    months = sorted({r[1].replace(day=1) for r in subset(orders)})
                    pairs = []
                    for m in months:
                        os = [r for r in subset(orders) if r[1].replace(day=1) == m]
                        rs = [
                            r
                            for r in subset(reviews)
                            if r[1].replace(day=1) == m and r[2] is not None
                        ]
                        if rs:
                            pairs.append(
                                (
                                    m,
                                    expected("delivered_revenue", os, rs, []),
                                    expected("average_rating_10", os, rs, []),
                                )
                            )
                    moves = [
                        ((b[1] > a[1]) - (b[1] < a[1]), (b[2] > a[2]) - (b[2] < a[2]))
                        for a, b in zip(pairs, pairs[1:], strict=False)
                        if (b[0].year - a[0].year) * 12 + b[0].month - a[0].month == 1
                    ]
                    value = (
                        len(moves)
                        if fact.metric == "movement_intervals"
                        else sum(x == y and x != 0 for x, y in moves)
                        if fact.metric == "same_direction_months"
                        else sum(x * y == -1 for x, y in moves)
                    )
                elif fact.metric == "negative_aspect_mentions":
                    native = fact.label.split()[0]
                    value = sum(r[2] == native and r[3] == "negative" for r in subset(aspects))
                else:
                    value = expected(fact.metric, subset(orders), subset(reviews), subset(aspects))
                assert value is not None and math.isclose(
                    value, fact.value, rel_tol=1e-10, abs_tol=1e-7
                ), (case, fact.ref, fact.metric, value, fact.value)
            byref = {f.ref: f for f in packet.facts}
            for c in packet.comparison_facts:
                a, b = byref[c["left_fact_ref"]], byref[c["right_fact_ref"]]
                assert c["relation"] == (
                    "HIGHER" if a.value > b.value else "LOWER" if a.value < b.value else "EQUAL"
                )
                assert math.isclose(c["difference"], a.value - b.value, abs_tol=1e-7)
            for w in packet.why_evidence:
                monthly = {}
                for row in orders:
                    if row[0] == w["restaurant_id"]:
                        month = row[1].replace(day=1)
                        monthly.setdefault(month, []).append(row)
                lowest = min(
                    monthly, key=lambda m: (expected("delivered_revenue", monthly[m], [], []), m)
                )
                assert (
                    str(lowest)[:7] == w["lowest_revenue_month"] and w["cause_available"] is False
                )
            for evidence in packet.retrieved_reviews:
                row = conn.execute(
                    "SELECT restaurant_id,calendar_date,review_text,order_id FROM fact_review_v2 JOIN dim_date USING(date_key) WHERE review_id=%s",
                    (evidence.review_id,),
                ).fetchone()
                assert (
                    row
                    and row[0] == evidence.restaurant_id
                    and plan.start_date <= row[1] <= plan.end_date
                    and row[2].startswith(evidence.text)
                    and row[3] == evidence.order_id
                )
            if result["answer_mode"] == "QWEN_GENERATED":
                validate_text(result["answer"], packet)
            results.append(
                {
                    "case": case,
                    "answer_mode": result["answer_mode"],
                    "facts_checked": len(packet.facts),
                    "reviews_checked": len(packet.retrieved_reviews),
                    "raw_database_agreement": "PASS",
                    "current_answer_validator": "PASS",
                }
            )
    output = {
        "status": "PASS",
        "cases": results,
        "facts_checked": sum(r["facts_checked"] for r in results),
        "reviews_checked": sum(r["reviews_checked"] for r in results),
        "method": "Independent Python aggregation of raw canonical rows; standard-library Pearson; current generated-answer validator",
    }
    Path("/tmp/cross_report_verification.json").write_text(
        json.dumps(output, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(output))


if __name__ == "__main__":
    main()
