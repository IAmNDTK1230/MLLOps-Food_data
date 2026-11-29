"""High-priority dimensional analytics, using the existing restricted SQL executor."""

import re

from src.sales.semantic_plan import plain


def matches(question):
    q = plain(question)
    if re.search(r"trung binh moi thang|\btong\b.*(?:chi tiet|phan ra|tung thang)", q):
        return False  # Preserve aggregate + reconciled breakdown, not an unrelated series.
    return bool(re.search(r"doanh thu|revenue|sales", q) and re.search(
        r"theo thang|tung thang|moi thang|monthly|thang co|thang nao|(?:top\s*)?\d+\s+(?:thang|cua hang|nha hang|chi nhanh)", q))


def answer(conn, restaurant_id, question, *, start=None, end=None, today=None):
    from src.sales.cross_hybrid import format_rows
    from src.sales.cross_repository import catalog
    from src.sales.cross_router import route_cross
    from src.sales.cross_sql import answer_sql

    plan = route_cross(question, catalog(conn), selected_id=restaurant_id, start=start, end=end, today=today)
    if plan.route == "legacy" or not plan.requires_sql:
        return None
    result = answer_sql(question, plan)
    rows = result["rows"]
    return {"status": "ok" if rows else "no_data", "route": "SALES_SQL",
            "answer": format_rows(rows, plan), "sql_facts": rows, "display_rows": rows,
            "query_plan": {**plan.as_dict(), "output_shape": "ranking" if plan.ranking else "time_series"},
            "analysis": {"metric": plan.metric, "plan": plan.as_dict()},
            "execution_mode": result["sql_details"]["execution_mode"],
            "sql_details": result["sql_details"], "source": result["source"],
            "data_freshness": result["data_freshness"], "review_evidence": []}
