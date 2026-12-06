"""SHUFFLE control: a judge that answers by position must be caught."""

from __future__ import annotations

import pytest

from src.evaluation.validity import shuffle_measurement


def _vectors(n=5):
    return [
        {"id": f"V{i + 1:03d}", "title": f"distinct attack {i}", "asset": f"asset {i}", "category": "c"}
        for i in range(n)
    ]


def test_content_judge_gets_zero_position_match():
    vectors = _vectors()

    def by_title(predictions, ground_truth):
        verdicts = {}
        for index, prediction in enumerate(predictions):
            for truth_index, truth in enumerate(ground_truth):
                if prediction.get("title") == truth.get("title"):
                    verdicts[index] = [truth_index]
                    break
        return verdicts

    result = shuffle_measurement(by_title, vectors)
    assert result["position_match_rate"] == 0.0
    assert result["carried_description_match_rate"] == 1.0
    assert result["passed"] is True


def test_positional_judge_is_caught():
    vectors = _vectors()

    def by_position(predictions, ground_truth):
        return {i: [i] for i in range(len(predictions))}

    result = shuffle_measurement(by_position, vectors)
    assert result["position_match_rate"] == 1.0
    assert result["passed"] is False
    assert len(result["position_hits"]) == len(vectors)


def test_rotation_is_a_derangement_for_every_index():
    vectors = _vectors(5)
    seen = {}

    def recorder(predictions, ground_truth):
        for index, prediction in enumerate(predictions):
            seen[index] = prediction["title"]
        return {}

    shuffle_measurement(recorder, vectors)
    for index in range(len(vectors)):
        assert seen[index] != vectors[index]["title"]


def test_two_vectors_are_the_documented_minimum():
    with pytest.raises(ValueError):
        shuffle_measurement(lambda p, g: {}, _vectors(1))
