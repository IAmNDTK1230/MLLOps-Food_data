import numpy as np
import pytest

from src.experiments.absa.data import (  # Compatibility export; preserve the original module namespace.
    ASPECTS as ASPECTS,
)
from src.experiments.absa.data import records as records
from src.experiments.absa.metrics import overall, score


def test_false_positive_mentions_and_missed_mentions_both_count():
    gold = np.zeros((2, 12), dtype=int)
    pred = gold.copy()
    gold[0, 0] = 1
    pred[1, 1] = 1
    result = score(gold, pred)
    assert result["mentioned_micro_f1"] == 0
    assert result["exact_match"] == 0
    assert result["confusion_matrix"][1][0] == 1
    assert result["confusion_matrix"][0][1] == 1


def test_overall_no_aspect_is_not_silently_gold_neutral():
    assert overall([0] * 12) == "NO_ASPECT"
    assert overall([1, 2] + [0] * 10) == "NEUTRAL"
    assert overall([1, 3] + [0] * 10) == "NEUTRAL"
    assert overall([2] * 12) == "NEGATIVE"


def test_perfect_prediction_and_invalid_schema():
    gold = np.array([[0, 1, 2, 3] * 3, [3, 2, 1, 0] * 3])
    result = score(gold, gold)
    assert result["exact_match"] == result["micro_f1"] == result["mentioned_micro_f1"] == 1
    with pytest.raises(ValueError):
        score(np.zeros((1, 11)), np.zeros((1, 11)))
