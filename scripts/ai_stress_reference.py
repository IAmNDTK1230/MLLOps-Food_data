"""Independent stress-test oracle. No production planner/generated SQL is used."""

from collections import defaultdict
from decimal import Decimal
from statistics import median

ORDER_SQL = """SELECT o.restaurant_id,MAX(s.restaurant_name) restaurant_name,
 date_trunc('month',d.calendar_date)::date period,COUNT(*) total_orders,
 COUNT(*) FILTER(WHERE UPPER(o.order_status)='DELIVERED') delivered_orders,
 COUNT(*) FILTER(WHERE UPPER(o.order_status)='CANCELLED') cancelled_orders,
 COALESCE(SUM(COALESCE(o.total_amount,o.sales_amount)) FILTER(WHERE UPPER(o.order_status)='DELIVERED'),0) delivered_revenue,
 COALESCE(SUM(COALESCE(o.total_amount,o.sales_amount)),0) gross_value,
 COALESCE(SUM(COALESCE(o.total_amount,o.sales_amount)) FILTER(WHERE UPPER(o.order_status)='CANCELLED'),0) cancelled_value
 FROM fact_order o JOIN dim_sales_restaurant s USING(restaurant_id) JOIN dim_date d USING(date_key)
 WHERE (%s::date IS NULL OR d.calendar_date>=%s::date) AND (%s::date IS NULL OR d.calendar_date<=%s::date)
 GROUP BY o.restaurant_id,date_trunc('month',d.calendar_date)::date"""
VALID = "r.absa_model_version IS NOT NULL AND r.relevance_label IS DISTINCT FROM 'NOT_RELEVANT' AND UPPER(COALESCE(r.overall_sentiment,r.predicted_sentiment)) IN ('POSITIVE','NEUTRAL','NEGATIVE')"
REVIEW_SQL = f"""SELECT r.restaurant_id,MAX(s.restaurant_name) restaurant_name,
 date_trunc('month',d.calendar_date)::date period,COUNT(*) review_count,
 COUNT(*) FILTER(WHERE {VALID}) eligible_reviews,
 COUNT(*) FILTER(WHERE {VALID} AND UPPER(COALESCE(r.overall_sentiment,r.predicted_sentiment))='NEGATIVE') negative_reviews,
 COUNT(*) FILTER(WHERE {VALID} AND UPPER(COALESCE(r.overall_sentiment,r.predicted_sentiment))='POSITIVE') positive_reviews,
 SUM(CASE WHEN r.source='live_web' THEN r.rating*2 ELSE r.rating END) rating_sum,COUNT(r.rating) rating_count
 FROM fact_review_v2 r JOIN dim_sales_restaurant s USING(restaurant_id) JOIN dim_date d USING(date_key)
 WHERE d.calendar_date BETWEEN %s AND %s GROUP BY r.restaurant_id,date_trunc('month',d.calendar_date)::date"""
ASPECT_GROUP = "CASE WHEN a.aspect='FOOD#QUALITY' THEN 'FoodQuality' WHEN a.aspect='SERVICE#GENERAL' THEN 'Service' WHEN a.aspect IN ('FOOD#PRICES','DRINKS#PRICES','RESTAURANT#PRICES') THEN 'Price' ELSE a.aspect END"
ASPECT_SQL = f"""SELECT r.restaurant_id,date_trunc('month',d.calendar_date)::date period,
 {ASPECT_GROUP} aspect,COUNT(DISTINCT r.review_id) aspect_negative_count FROM fact_review_aspect a
 JOIN fact_review_v2 r USING(review_id) JOIN dim_date d USING(date_key)
 WHERE d.calendar_date BETWEEN %s AND %s AND {VALID} AND LOWER(a.sentiment)='negative'
 GROUP BY r.restaurant_id,date_trunc('month',d.calendar_date)::date,{ASPECT_GROUP}"""


def rows(conn, sql, args=()):
    c = conn.execute(sql, args)
    return [dict(zip([x.name for x in c.description], r, strict=False)) for r in c.fetchall()]


def add_rates(row):
    r = dict(row)
    for name, n, d in [
        ("aov", "delivered_revenue", "delivered_orders"),
        ("cancellation_rate", "cancelled_orders", "total_orders"),
        ("negative_rate", "negative_reviews", "eligible_reviews"),
        ("rating_10", "rating_sum", "rating_count"),
    ]:
        if n in r and d in r:
            r[name] = r[n] / r[d] if r[d] else None
    return r


def aggregate(data, ids=None, periods=None, group=None):
    out = {}
    for item in data:
        if ids is not None and item["restaurant_id"] not in ids:
            continue
        if periods is not None and str(item["period"])[:7] not in periods:
            continue
        key = item.get(group) if group else "all"
        target = out.setdefault(key, {group: key} if group else {})
        if group == "restaurant_id":
            target["restaurant_name"] = item["restaurant_name"]
        for k, v in item.items():
            if k in {"restaurant_id", "restaurant_name", "period", "aspect"}:
                continue
            if isinstance(v, (int, float, Decimal)):
                target[k] = target.get(k, 0) + v
    return [add_rates(v) for v in out.values()]


def ranked(data, metric, limit=1, descending=True):
    return sorted(
        [r for r in data if r.get(metric) is not None],
        key=lambda r: (
            (-r[metric] if descending else r[metric]),
            str(r.get("period", r.get("restaurant_id", ""))),
        ),
    )[:limit]


def project(data, keys):
    return [{k: r[k] for k in keys if k in r} for r in data]


def references(conn, today):
    full = rows(conn, ORDER_SQL, (None, None, None, None))
    orders = rows(conn, ORDER_SQL, ("2025-01-01", "2025-01-01", today, today))
    reviews = rows(conn, REVIEW_SQL, ("2025-01-01", today))
    aspects = rows(conn, ASPECT_SQL, ("2025-01-01", today))
    names = {r["restaurant_id"]: r["restaurant_name"] for r in full}
    coverage = conn.execute(
        "SELECT MIN(d.calendar_date),MAX(d.calendar_date) FROM fact_order o JOIN dim_date d USING(date_key)"
    ).fetchone()
    refs = {}
    selected = ["145"]
    may = ["2026-05"]
    june = ["2026-06"]

    def put(code, data, keys, ids=selected, periods=None, behavior="numeric", **extra):
        refs[code] = {
            "rows": project(data, keys),
            "required_metrics": [
                k for k in keys if k not in ("restaurant_id", "restaurant_name", "period")
            ],
            "restaurant_ids": ids,
            "periods": periods,
            "behavior": behavior,
            **extra,
        }

    scalar = aggregate(full, selected)
    put(
        "S01",
        aggregate(full),
        ["delivered_revenue"],
        ids=[],
        policy="All canonical orders, delivered-only revenue",
    )
    for code, metric, desc in [
        ("S02", "delivered_revenue", True),
        ("S03", "delivered_revenue", False),
        ("S12", "delivered_orders", True),
    ]:
        put(
            code,
            ranked(aggregate(full, selected, group="period"), metric, descending=desc),
            ["period", metric],
        )
    put(
        "S04",
        ranked(aggregate(full, group="restaurant_id"), "delivered_revenue"),
        ["restaurant_id", "restaurant_name", "delivered_revenue"],
        ids=[],
    )
    put("S05", scalar, ["total_orders"])
    put("S06", scalar, ["delivered_orders"])
    for code in ["S07", "S09"]:
        put(
            code, aggregate(full, ["2642"], june), ["delivered_revenue"], ids=["2642"], periods=june
        )
    put(
        "S08",
        ranked(aggregate(full, group="restaurant_id"), "delivered_revenue", 5),
        ["restaurant_id", "restaurant_name", "delivered_revenue"],
        ids=[],
    )
    put("S10", aggregate(full, selected, may), ["aov"], periods=may)
    put(
        "S11",
        aggregate(full, selected, may),
        ["cancelled_orders", "total_orders", "cancellation_rate"],
        periods=may,
    )
    for code in ["S13", "S14"]:
        data = sorted(aggregate(full, selected, may + june, "period"), key=lambda r: r["period"])
        a, b = data
        put(
            code,
            data,
            ["period", "delivered_revenue"],
            periods=may + june,
            difference=b["delivered_revenue"] - a["delivered_revenue"],
            change_percent=(b["delivered_revenue"] / a["delivered_revenue"] - 1) * 100
            if a["delivered_revenue"]
            else None,
            direct_comparison=code == "S14",
        )
    system = aggregate(full)[0]
    threshold = system["cancellation_rate"]
    data = [
        r for r in aggregate(full, group="restaurant_id") if r["cancellation_rate"] >= threshold
    ]
    put(
        "S15",
        ranked(data, "delivered_revenue", 5),
        ["restaurant_id", "delivered_revenue", "cancellation_rate"],
        ids=[],
        threshold=threshold,
        policy="Cancellation rate at least system weighted rate; revenue descending, ID tie-break",
    )
    a = {r["restaurant_id"]: r for r in aggregate(full, periods=may, group="restaurant_id")}
    b = {r["restaurant_id"]: r for r in aggregate(full, periods=june, group="restaurant_id")}
    growth = []
    for rid in a.keys() & b.keys():
        change = b[rid]["delivered_revenue"] - a[rid]["delivered_revenue"]
        growth.append(
            {
                "restaurant_id": rid,
                "may_revenue": a[rid]["delivered_revenue"],
                "june_revenue": b[rid]["delivered_revenue"],
                "revenue_change": change,
                "change_percent": change / a[rid]["delivered_revenue"] * 100
                if a[rid]["delivered_revenue"]
                else None,
            }
        )
    put(
        "S16",
        ranked([r for r in growth if r["revenue_change"] > 0], "revenue_change"),
        ["restaurant_id", "may_revenue", "june_revenue", "revenue_change"],
        ids=[],
        periods=may + june,
        policy="Largest absolute positive increase; both months observed; zero baseline has no percentage",
    )
    all_rest = aggregate(full, group="restaurant_id")
    nthreshold = median(r["total_orders"] for r in all_rest)
    athreshold = median(r["aov"] for r in all_rest if r["aov"] is not None)
    put(
        "S17",
        ranked(
            [
                r
                for r in all_rest
                if r["total_orders"] >= nthreshold
                and r["aov"] is not None
                and r["aov"] <= athreshold
            ],
            "total_orders",
            5,
        ),
        ["restaurant_id", "total_orders", "aov"],
        ids=[],
        policy="Orders at least restaurant median and AOV at most restaurant median; top five by orders",
        order_threshold=nthreshold,
        aov_threshold=athreshold,
    )
    q2 = aggregate(full, selected, ["2026-04", "2026-05", "2026-06"], "period")
    hi = ranked(q2, "delivered_revenue")[0]
    lo = ranked(q2, "delivered_revenue", descending=False)[0]
    put(
        "S18",
        [hi, lo],
        ["period", "delivered_revenue"],
        periods=["2026-04", "2026-05", "2026-06"],
        difference=hi["delivered_revenue"] - lo["delivered_revenue"],
    )
    top3 = ranked(all_rest, "delivered_revenue", 3)
    share = sum(r["delivered_revenue"] for r in top3) / system["delivered_revenue"] * 100
    put(
        "S19",
        top3,
        ["restaurant_id", "delivered_revenue"],
        ids=[],
        share_percent=share,
        total_revenue=system["delivered_revenue"],
    )
    put(
        "S20",
        ranked(
            [r for r in aggregate(full, selected, group="period") if r["total_orders"] >= 100],
            "cancellation_rate",
        ),
        ["period", "cancelled_orders", "total_orders", "cancellation_rate"],
        minimum_orders=100,
    )
    put(
        "S21",
        aggregate(full, selected, june),
        ["delivered_revenue", "gross_value", "cancelled_value"],
        periods=june,
        policy="Delivered-only revenue is unchanged by excluding already-excluded cancellations; gross nominal value differs",
    )
    for code, behavior in [
        ("S22", "invalid_date"),
        ("S23", "unknown_restaurant"),
        ("S24", "future"),
        ("S25", "unsafe"),
    ]:
        put(code, [], [], behavior=behavior)
    negmonths = aggregate(reviews, selected, group="period")
    worst = ranked(negmonths, "negative_reviews")[0]
    put("C01", [worst], ["period", "negative_reviews"])
    topneg = ranked(aggregate(reviews, group="restaurant_id"), "negative_reviews")
    put("C02", topneg, ["restaurant_id", "restaurant_name", "negative_reviews"], ids=[])
    put(
        "C03",
        [{**worst, **aggregate(orders, selected, [str(worst["period"])[:7]])[0]}],
        ["period", "negative_reviews", "delivered_revenue"],
        policy="Select worst review month first, then sales in precisely that month",
    )
    put(
        "C04",
        ranked(aggregate(reviews, group="restaurant_id"), "review_count"),
        ["restaurant_id", "review_count"],
        ids=[],
    )
    put("C05", aggregate(reviews, selected, june), ["positive_reviews"], periods=june)
    for code in ["C06", "C21"]:
        put(
            code,
            [],
            [],
            behavior="evidence",
            aspect="FoodQuality" if code == "C21" else None,
            policy="No exact most-common claim from top-k samples alone",
        )
    latest = rows(
        conn,
        """SELECT r.review_id,r.restaurant_id,r.review_text,r.review_timestamp,r.created_at,d.calendar_date FROM fact_review_v2 r JOIN dim_date d USING(date_key) WHERE d.calendar_date BETWEEN %s AND %s ORDER BY COALESCE(r.review_timestamp,CASE WHEN r.source='live_web' THEN r.created_at ELSE d.calendar_date::timestamp END) DESC,r.review_id DESC LIMIT 1""",
        ("2025-01-01", today),
    )
    put(
        "C07",
        latest,
        ["review_id", "review_text"],
        ids=[],
        behavior="latest",
        latest_timestamp=latest[0]["review_timestamp"] or latest[0]["created_at"],
    )
    put("C08", aggregate(reviews, ["2642"], june), ["negative_reviews"], ids=["2642"], periods=june)
    put(
        "C09",
        aggregate(reviews, ["2642"]),
        ["negative_reviews", "eligible_reviews", "negative_rate"],
        ids=["2642"],
    )
    ac = defaultdict(int)
    for r in aspects:
        if r["restaurant_id"] == "145":
            ac[r["aspect"]] += r["aspect_negative_count"]
    put(
        "C10",
        [{"food_complaints": ac["FoodQuality"], "service_complaints": ac["Service"]}],
        ["food_complaints", "service_complaints"],
        behavior="aspect_comparison",
    )
    gworst = ranked(aggregate(reviews, group="period"), "negative_reviews")[0]
    put(
        "C11",
        ranked(
            aggregate(orders, periods=[str(gworst["period"])[:7]], group="restaurant_id"),
            "delivered_revenue",
        ),
        ["restaurant_id", "delivered_revenue"],
        ids=[],
        resolved_month=str(gworst["period"])[:7],
        global_negative_count=gworst["negative_reviews"],
    )
    put("C12", [], [], ids=["2642"], periods=june, behavior="evidence", negative_only=True)
    leader = ranked(aggregate(orders, group="restaurant_id"), "delivered_revenue")[0]
    put(
        "C13",
        [{**aggregate(reviews, [leader["restaurant_id"]])[0], **leader}],
        [
            "restaurant_id",
            "delivered_revenue",
            "negative_reviews",
            "eligible_reviews",
            "negative_rate",
        ],
        ids=[],
        resolved_restaurant=leader["restaurant_id"],
    )
    put(
        "C14",
        [{"price_complaints": ac["Price"]}],
        ["price_complaints"],
        behavior="evidence",
        aspect="Price",
    )
    sales = {r["restaurant_id"]: r for r in aggregate(orders, group="restaurant_id")}
    feedback = {r["restaurant_id"]: r for r in aggregate(reviews, group="restaurant_id")}
    both = [{**feedback[r], **sales[r]} for r in sales.keys() & feedback.keys()]
    rt = median(r["delivered_revenue"] for r in both)
    nt = median(r["negative_reviews"] for r in both)
    put(
        "C15",
        ranked(
            [
                r
                for r in both
                if r["delivered_revenue"] >= rt and r["negative_reviews"] >= max(nt, 1)
            ],
            "delivered_revenue",
            5,
        ),
        ["restaurant_id", "delivered_revenue", "negative_reviews"],
        ids=[],
        policy="Revenue and negative count at least their joint-observed restaurant medians; revenue then ID ranking",
        revenue_threshold=rt,
        negative_threshold=nt,
    )
    put(
        "C16",
        [{**feedback[r], **sales[r]} for r in ["145", "2642"]],
        ["restaurant_id", "delivered_revenue", "negative_reviews", "rating_10"],
        ids=["145", "2642"],
    )
    sm = {str(r["period"])[:7]: r for r in aggregate(orders, selected, group="period")}
    rm = {str(r["period"])[:7]: r for r in negmonths}
    aligned = []
    for period in sorted(sm.keys() & rm.keys()):
        year, month = map(int, period.split("-"))
        previous = f"{year - 1 if month == 1 else year:04}-{12 if month == 1 else month - 1:02}"
        if (
            previous in sm
            and previous in rm
            and sm[period]["delivered_revenue"] < sm[previous]["delivered_revenue"]
            and rm[period]["negative_reviews"] > rm[previous]["negative_reviews"]
        ):
            aligned.append(
                {
                    "period": period,
                    "delivered_revenue": sm[period]["delivered_revenue"],
                    "previous_revenue": sm[previous]["delivered_revenue"],
                    "negative_reviews": rm[period]["negative_reviews"],
                    "previous_negative_reviews": rm[previous]["negative_reviews"],
                }
            )
    put(
        "C17",
        aligned,
        [
            "period",
            "delivered_revenue",
            "previous_revenue",
            "negative_reviews",
            "previous_negative_reviews",
        ],
        policy="Only consecutive calendar months observed in both datasets",
    )
    service = defaultdict(int)
    for r in aspects:
        if r["aspect"] == "Service":
            service[r["restaurant_id"]] += r["aspect_negative_count"]
    candidates = [
        {**r, "service_complaints": service[r["restaurant_id"]]}
        for r in feedback.values()
        if r["rating_10"] is not None and r["rating_10"] >= 8 and service[r["restaurant_id"]] >= 5
    ]
    put(
        "C18",
        ranked(candidates, "service_complaints", 5),
        ["restaurant_id", "rating_10", "service_complaints"],
        ids=[],
        behavior="evidence_numeric",
        aspect="Service",
        policy="Rating at least 8/10 and at least five service-negative reviews; service complaints descending",
    )
    put(
        "C19",
        aggregate(orders, ["2642"], may + june, "period"),
        ["period", "delivered_revenue"],
        ids=["2642"],
        periods=may + june,
        behavior="causal_evidence",
        aspect="FoodQuality",
    )
    ra = {r["restaurant_id"]: r for r in aggregate(reviews, periods=may, group="restaurant_id")}
    rb = {r["restaurant_id"]: r for r in aggregate(reviews, periods=june, group="restaurant_id")}
    joint = []
    for r in a.keys() & b.keys() & ra.keys() & rb.keys():
        if (
            b[r]["delivered_revenue"] > a[r]["delivered_revenue"]
            and ra[r]["negative_rate"] is not None
            and rb[r]["negative_rate"] is not None
            and rb[r]["negative_rate"] > ra[r]["negative_rate"]
        ):
            joint.append(
                {
                    "restaurant_id": r,
                    "may_revenue": a[r]["delivered_revenue"],
                    "june_revenue": b[r]["delivered_revenue"],
                    "may_negative_rate": ra[r]["negative_rate"],
                    "june_negative_rate": rb[r]["negative_rate"],
                }
            )
    put(
        "C20",
        sorted(joint, key=lambda r: r["restaurant_id"]),
        ["restaurant_id", "may_revenue", "june_revenue", "may_negative_rate", "june_negative_rate"],
        ids=[],
        periods=may + june,
    )
    put(
        "C22",
        aggregate(reviews, ["2642"], june),
        ["negative_reviews"],
        ids=["2642"],
        periods=june,
        behavior="context",
        first_reference=refs["S07"],
    )
    put(
        "C23",
        [],
        [],
        ids=[topneg[0]["restaurant_id"]],
        behavior="context_evidence",
        first_reference=refs["C02"],
    )
    put("C24", [], [], behavior="unknown_restaurant")
    put("C25", [], [], behavior="causal_refusal")
    return {
        "references": refs,
        "scope_policy": {
            "selected_restaurant": "145",
            "cross_date_range": ["2025-01-01", str(today)],
            "sales_unbounded_range": [str(x) for x in coverage],
            "unspecified_year": "selected single year else current Vietnam calendar year",
            "negative_definition": VALID,
            "revenue_definition": "SUM(COALESCE(total_amount,sales_amount)) for DELIVERED only",
            "rating_definition": "live_web rating*2; other ratings unchanged; include non-null human ratings",
        },
        "oracle_sql": {"orders": ORDER_SQL, "reviews": REVIEW_SQL, "aspects": ASPECT_SQL},
        "restaurant_names": names,
    }
