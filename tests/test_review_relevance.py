import pytest

from src.foody.review_models import relevance
from src.foody.review_models.phobert_absa_adapter import PhoBERTABSAAdapter

POLITICAL = "Hội nghị Trung ương III khóa X đã ban hành Nghị quyết số 04-NQ/TW ngày 21/8/2006 về nội dung..."


class Proxy:
    classes_ = [0, 1]

    def __init__(self, p):
        self.p = p

    def predict_proba(self, texts):
        return [[1 - self.p, self.p]]


@pytest.mark.parametrize(
    ("prob", "text", "label", "decision"),
    [
        (0.2, POLITICAL, "NOT_RELEVANT", "CONFIDENT_NEWS_PROXY"),
        (0.8, POLITICAL, "RELEVANT", "CONFIDENT_RESTAURANT_PROXY"),
        (0.3, POLITICAL, "NOT_RELEVANT", "UNCERTAIN"),
        (0.3, "Phục vụ chậm", "RELEVANT", "SHORT_DOMAIN_GUARDRAIL"),
    ],
)
def test_exact_original_thresholds_and_uncertain_policy(monkeypatch, prob, text, label, decision):
    monkeypatch.setattr(
        relevance,
        "proxy_resources",
        lambda: (Proxy(prob), {"low": 0.2, "high": 0.8, "max_words": 120}, "a" * 64),
    )
    result = relevance.relevance_gate(text)
    assert result["relevance_label"] == label and result["proxy_decision"] == decision


def test_not_relevant_skips_model_loading(monkeypatch):
    monkeypatch.setattr(
        "src.foody.review_models.phobert_absa_adapter.load_phobert_resources",
        lambda *_: pytest.fail("ABSA loaded for irrelevant input"),
    )
    result = PhoBERTABSAAdapter().predict(POLITICAL)
    assert result["overall_sentiment"] == "NOT_RELEVANT"
    assert result["aspect_status"] == "SKIPPED_NOT_RELEVANT" and result["aspects"] == []


@pytest.mark.parametrize("text", ["Ngon", "Dở", "Đắt", "Phục vụ chậm", "Không quay lại"])
def test_short_dining_reviews_remain_relevant(text):
    assert relevance.relevance_gate(text)["relevance_label"] == "RELEVANT"
