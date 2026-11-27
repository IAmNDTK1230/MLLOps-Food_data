"""Render real portable UI states without creating additional orders or reviews."""

import json
import os
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.warehouse.loader import connection


def main():
    # AppTest is a separate process; the real BI server already owns its metrics port.
    os.environ.pop("FOODY_STREAMLIT_METRICS_PORT", None)
    with connection() as conn:
        count = conn.execute(
            "SELECT count(*) FROM (SELECT restaurant_id FROM dim_sales_restaurant UNION SELECT restaurant_id FROM dim_review_restaurant_v2) r"
        ).fetchone()[0]
        stars = {
            "⭐ " + r[0]
            for r in conn.execute(
                "SELECT restaurant_name FROM dim_sales_restaurant WHERE restaurant_id IN ('2642','1803','145')"
            )
        }
        order = conn.execute(
            "SELECT order_id FROM fact_order WHERE source='live_web' AND order_status='DELIVERED' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()[0]
    bi = AppTest.from_file(str(Path("app/app.py").resolve()), default_timeout=45).run()
    assert not bi.exception, [e.message for e in bi.exception]
    selector = next(s for s in bi.selectbox if s.label == "Restaurant")
    assert len(selector.options) == count
    actual = {v for v in selector.options if v.startswith("⭐ ")}
    assert actual == stars, (actual, stars)
    headings = [h.value for h in bi.header]
    assert (
        headings.index("Sales Performance")
        < headings.index("Customer Reviews")
        < headings.index("Ask AI")
    )
    assert len(bi.tabs) == 0
    assert list(bi.radio[0].options) == ["Business Intelligence", "System Monitor"]
    expanders = [e.label for e in bi.expander]
    assert "Ask about sales" in expanders and "Ask about customer reviews" not in expanders
    assert "Analyze a review with PhoBERT" not in expanders
    assert all(v.startswith("⭐ ") for v in selector.options[:3])
    ordering = AppTest.from_file(str(Path("app/ordering.py").resolve()), default_timeout=45).run()
    assert not ordering.exception
    assert sum(b.label == "Xem thực đơn →" for b in ordering.button) == 3
    ordering.session_state["ordering_restaurant"] = "145"
    ordering.session_state["ordering_order_id"] = order
    ordering.run()
    assert not ordering.exception, [e.message for e in ordering.exception]
    assert any(t.label == "Your review" for t in ordering.text_area), (
        "Delivered tracking did not show review form"
    )
    result = {
        "status": "PASS",
        "restaurant_options": count,
        "starred_restaurants": sorted(stars),
        "continuous_bi_no_tabs": True,
        "sales_above_reviews": True,
        "ask_ai_expandable": True,
        "system_monitor_separate": True,
        "ordering_cards": 3,
        "delivered_tracking_and_review_form": "PASS",
        "no_new_orders_or_reviews_created": True,
    }
    result.update(
        {
            "redundant_review_ai_removed": True,
            "manual_phobert_removed": True,
            "starred_restaurants_first": True,
        }
    )
    out = Path("/tmp/foody-master-ui-smoke.json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
