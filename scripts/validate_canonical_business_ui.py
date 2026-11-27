"""Read-only smoke of the BI page against the existing canonical demo database."""

import json
from pathlib import Path

from streamlit.testing.v1 import AppTest


def show():
    import streamlit as st

    from src.ui.business_view import render_business

    st.session_state["business_context_restaurant"] = "145"
    render_business(lambda *args, **kwargs: None)


def main():
    app = AppTest.from_function(show, default_timeout=30).run()
    headers = [h.value for h in app.header]
    errors = [e.value for e in app.error]
    result = {
        "status": "PASS" if not app.exception and not errors else "FAIL",
        "headers": headers,
        "errors": errors,
        "exception_count": len(app.exception),
        "metric_values": {m.label: m.value for m in app.metric},
    }
    assert headers == ["Sales Performance", "Customer Reviews", "Cross Analysis", "Ask AI"], headers
    assert not app.exception and not errors, result
    assert "Average rating /10" in result["metric_values"]
    Path("/tmp/business_ui_smoke.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
