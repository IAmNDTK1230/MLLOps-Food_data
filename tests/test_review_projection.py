"""Model-free gate-first presentation regressions; never touch production facts."""

import pytest
from streamlit.testing.v1 import AppTest

from src.ui import review_projection as projection


@pytest.fixture
def gate(monkeypatch):
    monkeypatch.setattr(projection, "projection_version", lambda: "fixture-v2")
    def set_label(label):
        monkeypatch.setattr(projection, "cached_gate", lambda *_: {
            "relevance_label": label, "proxy_decision": "UNCERTAIN"})
    return set_label


@pytest.mark.parametrize(("labels", "expected"), [
    (["positive"], "POSITIVE"), (["negative"], "NEGATIVE"),
    (["positive", "negative"], "NEUTRAL"), (["neutral"], "NEUTRAL"),
    ([], "NEUTRAL"), (["not_mentioned"], "NEUTRAL"),
])
def test_relevant_real_aspects_override_stale_aggregate(gate, labels, expected):
    gate("RELEVANT")
    aspects = [{"label": "FOOD#QUALITY", "sentiment": s, "score": .75} for s in labels]
    original = {"status": "SUCCESS", "result": {
        "overall_sentiment": "NOT_RELEVANT", "aspects": aspects}}
    result = projection.project_analysis("Món ăn", original)
    assert result["result"]["overall_sentiment"] == expected
    assert result["result"]["aspects"] == aspects
    assert original["result"]["overall_sentiment"] == "NOT_RELEVANT"


@pytest.mark.parametrize("text", ["Hội nghị Trung ương III khóa X", "Cấu hình kernel Linux"])
@pytest.mark.parametrize("status", ["SUCCESS", "PENDING"])
def test_rejected_text_never_falls_back_to_neutral(gate, text, status):
    gate("NOT_RELEVANT")
    result = projection.project_analysis(text, {"status": status, "result": {
        "overall_sentiment": "NEUTRAL", "aspects": []}})
    assert result["result"]["overall_sentiment"] == "NOT_RELEVANT"
    assert not result["result"]["aspects"]


def test_gate_failure_does_not_invent_sentiment(monkeypatch):
    def fail():
        raise ValueError("incompatible artifacts")
    monkeypatch.setattr(projection, "projection_version", fail)
    assert projection.project_analysis("Món ăn", {"status": "SUCCESS"}) == {"status": "UNAVAILABLE"}
    assert projection.project_analysis("", {"status": "SUCCESS"}) == {"status": "UNAVAILABLE"}


def test_relevant_pending_stays_pending(gate):
    gate("RELEVANT")
    assert projection.project_analysis("Món ăn", {"status": "PENDING"}) == {"status": "PENDING"}


def test_gate_cache_version_prevents_stale_reuse(monkeypatch):
    calls = []
    monkeypatch.setattr("src.foody.review_models.relevance.relevance_gate",
                        lambda text: calls.append(text) or {"relevance_label": "NOT_RELEVANT"})
    projection.cached_gate.cache_clear()
    projection.cached_gate("Text", "v1")
    projection.cached_gate("Text", "v1")
    projection.cached_gate("Text", "v2")
    assert len(calls) == 2
    projection.cached_gate.cache_clear()


@pytest.mark.parametrize("live", [True, False])
@pytest.mark.parametrize("label", ["RELEVANT", "NOT_RELEVANT"])
@pytest.mark.parametrize("rating", [1, 5])
def test_both_paths_label_only_and_stars_independent(gate, monkeypatch, live, label, rating):
    gate(label)
    aspects = [{"label": "FOOD#QUALITY", "sentiment": "positive", "score": .861}]
    monkeypatch.setattr("src.ordering.review_analysis.read_analysis", lambda _: {
        "status": "SUCCESS", "result": {"overall_sentiment": "NEUTRAL", "aspects": aspects}})
    row = {"review_id": "fixture", "review_text": "Original comment", "rating": rating,
           "created_at": "2026-11-28T00:00:00Z", "absa_model_version": "accepted",
           "overall_sentiment": "NEUTRAL", "stored_aspects": aspects}
    if live:
        row["customer_aspect_ratings"] = {}
    app = AppTest.from_string(
        "from src.ui.recent_reviews import render_reviews\n"
        f"render_reviews({[] if live else [row]!r}, {[row] if live else []!r}, 'AZ Tea')"
    ).run()
    assert not app.exception
    expected = "Positive" if label == "RELEVANT" else "Not Relevant"
    assert any(m.value == f"**{expected}**" for m in app.markdown)
    assert not any("Cảm xúc tổng thể:" in m.value for m in app.markdown)
    assert not any("SUCCESS" in c.value for c in app.caption)
    assert any(f"{rating}/" in c.value for c in app.caption)
    if label == "RELEVANT":
        assert app.expander[0].label == "PhoBERT"
        assert any("86.1%" in c.value for c in app.caption)
    else:
        assert not app.expander
