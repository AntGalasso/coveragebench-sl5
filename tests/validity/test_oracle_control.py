"""ORACLE control arithmetic, offline (metaprompt v6 Step 2)."""

from __future__ import annotations

import pytest

from src.evaluation.validity import (
    ORACLE_SELF_MATCH_MIN,
    in_scope_vectors,
    oracle_measurement,
)


def _truth(n=6):
    return [
        {"id": f"V{i + 1:03d}", "title": f"threat {i}", "asset": f"asset {i}", "category": "c", "in_scope": True}
        for i in range(n)
    ]


def _identity(predictions, ground_truth):
    return {i: [i] for i in range(len(predictions))}


def test_identity_judge_gives_full_self_match():
    truth = _truth()
    result = oracle_measurement(_identity, truth, truth)
    assert result["self_match_broad"] == 1.0
    assert result["self_match_full"] == 1.0
    assert result["cross_talk_mean"] == 0.0
    assert result["passed"] is True


def test_shifted_verdicts_fail_and_name_the_missed_vectors():
    truth = _truth(4)

    def shifted(predictions, ground_truth):
        return {i: [(i + 1) % len(predictions)] for i in range(len(predictions))}

    result = oracle_measurement(shifted, truth, truth)
    assert result["self_match_broad"] == 0.0
    assert result["passed"] is False
    assert result["self_match_broad"] < ORACLE_SELF_MATCH_MIN
    assert sorted(result["missed"]) == ["V001", "V002", "V003", "V004"]


def test_cross_talk_counts_the_other_vectors_per_threat():
    truth = _truth(4)

    def chatty(predictions, ground_truth):
        return {0: [0, 2], 1: [1], 2: [2], 3: [3, 0]}

    result = oracle_measurement(chatty, truth, truth)
    assert result["self_match_broad"] == 1.0
    assert result["self_match_full"] < 1.0
    assert result["cross_talk_mean"] == pytest.approx(0.5)
    pairs = {pair["vector"]: pair["also_matched"] for pair in result["cross_talk_pairs"]}
    assert pairs["V001"] == ["V003"]
    assert pairs["V004"] == ["V001"]


def test_oracle_requires_one_paraphrase_per_vector():
    truth = _truth(3)
    with pytest.raises(ValueError):
        oracle_measurement(_identity, truth[:2], truth)


def test_in_scope_filter_drops_out_of_scope_vectors():
    vectors = _truth(3) + [
        {"id": "V029", "title": "armed break-in", "asset": "a", "category": "c", "in_scope": False}
    ]
    kept = in_scope_vectors(vectors)
    assert [v["id"] for v in kept] == ["V001", "V002", "V003"]

    result = oracle_measurement(_identity, kept, kept)
    assert result["n_vectors"] == 3
