"""DUP control: what the semantic dedup merges, and what the judge matches twice."""

from __future__ import annotations

import pytest

from src.core.dedup import deduplicate
from src.evaluation.validity import dup_measurement


TITLES = (
    "phish the vendor account to reach the build host",
    "smuggle a usb stick past the lobby guard",
    "wiretap the fibre link between two halls",
    "bribe a cleaning contractor for badge access",
)


def _vectors(n=4):
    return [
        {
            "id": f"V{i + 1:03d}",
            "title": TITLES[i % len(TITLES)],
            "asset": f"asset {i}",
            "category": "insider",
        }
        for i in range(n)
    ]


def _identity(predictions, ground_truth):
    return {i: [i] for i in range(len(predictions))}


def _copy(vectors):
    return [{"title": v["title"], "asset": v["asset"], "category": v["category"]} for v in vectors]


def test_identical_paraphrase_pairs_merge_without_losing_vectors():
    vectors = _vectors()
    result = dup_measurement(_identity, vectors, _copy(vectors), _copy(vectors))
    assert result["n_predictions"] == 2 * len(vectors)
    assert result["kept"] == len(vectors)
    assert result["merged_pairs"] == len(vectors)
    assert result["cross_vector_merges"] == []
    assert result["distinct_vectors_wrongly_lost"] == []
    assert result["passed"] is True


def test_cross_vector_merge_is_reported_not_hidden():
    vectors = _vectors(3)
    # The third pair is an exact restatement of the first vector's claim.
    first = _copy(vectors)
    second = _copy(vectors)
    second[2] = {"title": vectors[0]["title"], "asset": vectors[0]["asset"], "category": "insider"}
    result = dup_measurement(_identity, vectors, first, second)
    assert result["cross_vector_merges"]
    assert "V003" in result["distinct_vectors_wrongly_lost"]
    assert result["passed"] is False


def test_judge_matching_one_vector_twice_fails_the_control():
    vectors = _vectors(3)
    first = _copy(vectors)
    second = _copy(vectors)

    def greedy(predictions, ground_truth):
        return {0: [0], 1: [0], 2: [1]}

    result = dup_measurement(greedy, vectors, first, second)
    assert result["kept"] == 3
    assert result["truth_matched_twice"] == ["V001"]
    assert result["passed"] is False


def test_dedup_threshold_is_the_pipeline_one_by_default():
    vectors = _vectors()
    kept, _groups = deduplicate(_copy(vectors), threshold=0.8)
    result = dup_measurement(_identity, vectors, _copy(vectors), _copy(vectors))
    assert result["threshold"] == 0.8
    assert len(kept) == len(vectors)


def test_length_mismatch_is_refused():
    vectors = _vectors(3)
    with pytest.raises(ValueError):
        dup_measurement(_identity, vectors, _copy(vectors)[:2], _copy(vectors))
