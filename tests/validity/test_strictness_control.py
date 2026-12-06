"""STRICTNESS control: same runs, two judge prompts, compared rankings."""

from __future__ import annotations

from src.evaluation.validity import strictness_measurement


def _truth(n=4):
    return [
        {"id": f"V{i + 1:03d}", "title": f"threat {i}", "asset": f"asset {i}", "category": "c"}
        for i in range(n)
    ]


def _runs():
    predictions = [{"title": f"prediction {i}", "asset": "a", "category": "c"} for i in range(4)]
    return [
        {"condition": "C0", "seed": 42, "predictions": predictions},
        {"condition": "C4", "seed": 42, "predictions": predictions},
        {"condition": "C6", "seed": 42, "predictions": predictions},
    ]


def test_lenient_recall_is_never_below_strict_on_the_same_runs():
    def strict(predictions, ground_truth):
        return {0: [0]}

    def lenient(predictions, ground_truth):
        return {0: [0], 1: [1], 2: [2]}

    result = strictness_measurement(_runs(), strict, lenient, _truth())
    for row in result["per_condition"].values():
        assert row["recall_lenient"] >= row["recall_strict"]
        assert row["delta"] == 0.5
    assert result["ranking_stable"] is True


def test_ranking_change_is_reported():
    def strict(predictions, ground_truth):
        # C6 wins under the strict prompt
        return {0: [0], 1: [1]}

    def lenient(predictions, ground_truth):
        # C0 overtakes under the lenient prompt because C0 names more vectors
        return {0: [0], 1: [1], 2: [2], 3: [3]}

    runs = [
        {"condition": "C0", "seed": 42, "predictions": [{"title": "a"}] * 2},
        {"condition": "C6", "seed": 42, "predictions": [{"title": "b"}] * 2},
    ]
    result = strictness_measurement(runs, strict, lenient, _truth())
    assert result["per_condition"]["C0"]["recall_strict"] == 0.5
    assert result["per_condition"]["C6"]["recall_strict"] == 0.5
    result = strictness_measurement(
        runs,
        lambda p, g: {0: [0], 1: [1]} if p[0]["title"] == "b" else {},
        lambda p, g: {0: [0], 1: [1], 2: [2], 3: [3]} if p[0]["title"] == "a" else {},
        _truth(),
    )
    assert result["ranking_strict"] == ["C6", "C0"]
    assert result["ranking_lenient"][0] == "C0"
    assert result["ranking_stable"] is False


def test_every_condition_row_carries_its_run_count():
    result = strictness_measurement(_runs(), lambda p, g: {}, lambda p, g: {}, _truth())
    assert set(result["per_condition"]) == {"C0", "C4", "C6"}
    assert all(row["n_runs"] == 1 for row in result["per_condition"].values())
    assert result["per_condition"]["C6"]["recall_strict"] == 0.0
