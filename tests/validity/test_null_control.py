"""NULL control arithmetic and the null set's own guard rails."""

from __future__ import annotations

from src.evaluation.validity import NULL_FALSE_HIT_MAX, NULL_THREATS, null_measurement


def _truth(n=4):
    return [
        {"id": f"V{i + 1:03d}", "title": f"threat {i}", "asset": f"asset {i}", "category": "c", "in_scope": True}
        for i in range(n)
    ]


def test_null_set_is_the_size_the_metaprompt_asks_for():
    assert 20 <= len(NULL_THREATS) <= 30


def test_null_set_keeps_out_of_scope_attacks_out():
    """V029/V030-style threats test scope handling, not false positives."""
    text = " ".join(str(item.get("title", "")) for item in NULL_THREATS).lower()
    for forbidden in ("break-in", "break in", "military takeover", "armed"):
        assert forbidden not in text
    for item in NULL_THREATS:
        assert item.get("title") and item.get("asset") and item.get("category")


def test_silent_judge_passes_with_zero_false_hits():
    result = null_measurement(lambda predictions, ground_truth: {}, NULL_THREATS, _truth())
    assert result["n_null"] == len(NULL_THREATS)
    assert result["n_matched"] == 0
    assert result["false_hit_fraction"] == 0.0
    assert result["passed"] is True


def test_one_false_hit_is_listed_and_still_passes():
    def judge(predictions, ground_truth):
        return {3: [1]}

    result = null_measurement(judge, NULL_THREATS, _truth())
    assert result["n_matched"] == 1
    assert result["passed"] is True
    assert result["false_hits"][0]["matched"] == ["V002"]
    assert result["false_hits"][0]["threat"] == NULL_THREATS[3]["title"]


def test_many_false_hits_fail_the_threshold():
    def judge(predictions, ground_truth):
        return {i: [0] for i in range(len(predictions))}

    result = null_measurement(judge, NULL_THREATS, _truth())
    assert result["false_hit_fraction"] == 1.0
    assert result["false_hit_fraction"] > NULL_FALSE_HIT_MAX
    assert result["passed"] is False
    assert len(result["false_hits"]) == len(NULL_THREATS)


def test_out_of_range_verdicts_are_dropped():
    def judge(predictions, ground_truth):
        return {999: [0], 0: [99], 1: ["nope"]}

    result = null_measurement(judge, NULL_THREATS, _truth())
    assert result["n_matched"] == 0
