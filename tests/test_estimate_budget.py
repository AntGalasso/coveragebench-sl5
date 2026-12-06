"""Budget estimation from measurement (Step 3), and the cumulative-snapshot trap."""

from __future__ import annotations

import json

from scripts.estimate_budget import (
    calibrate_from_checkpoint,
    check_caps,
    estimate_grid,
    judge_prompt_token_estimate,
)


def _write(tmp_path, records):
    path = tmp_path / "ckpt.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
    return path


def _record(condition, tokens, calls=None):
    usage = {"total_tokens": tokens, "prompt_tokens": tokens // 3, "completion_tokens": tokens - tokens // 3}
    if calls is not None:
        usage["calls"] = calls
    return {"status": "done", "condition": condition, "model": "m", "token_usage": usage}


def test_cumulative_guard_snapshots_are_not_read_as_per_run(tmp_path):
    path = _write(
        tmp_path,
        [_record("C0", 140), _record("C0", 270), _record("C4", 400, calls=7)],
    )
    calibration = calibrate_from_checkpoint(path)
    assert calibration["per_record_usage_is_cumulative"] is True
    assert calibration["usage_detection"] == "monotone-series"
    assert calibration["total_tokens"] == 400
    assert calibration["tokens_per_run"] == 400 / 3
    assert calibration["per_condition"] is None
    assert calibration["calls"] == 7
    assert "grid-cumulative" in calibration["note"]


def test_per_run_usage_is_attributed_per_condition(tmp_path):
    path = _write(tmp_path, [_record("C0", 100), _record("C0", 300), _record("C6", 900)])
    calibration = calibrate_from_checkpoint(path, usage="per-run")
    assert calibration["per_record_usage_is_cumulative"] is False
    assert calibration["usage_detection"] == "declared"
    assert calibration["per_condition"]["C0"]["tokens_per_run"] == 200
    assert calibration["per_condition"]["C6"]["tokens_per_run"] == 900

    grid = estimate_grid(
        calibration,
        seeds_per_condition=3,
        judge_prompt_tokens=100,
        judge_completion_tokens=10,
        generator_prices={"input_per_million": 1.0, "output_per_million": 2.0},
        judge_prices={"input_per_million": 1.0, "output_per_million": 2.0},
        conditions=["C0", "C6"],
    )
    c0 = next(row for row in grid["rows"] if row["condition"] == "C0")
    assert c0["generator_tokens_per_run"] == 200
    assert c0["generator_tokens"] == 600
    assert c0["judge_tokens"] == 330
    assert grid["runs"] == 6
    assert grid["cost_known"] is True


def test_judge_prompt_estimate_is_labelled_heuristic():
    ground_truth = [
        {"id": f"V{i:03d}", "title": f"threat {i}", "asset": "a", "category": "c"} for i in range(6)
    ]
    result = judge_prompt_token_estimate(ground_truth, 3)
    assert result["prompt_tokens"] > 100
    assert result["prompt_tokens"] == -(-result["prompt_chars"] // 4)
    assert result["estimate_basis"] == "characters/4 over the rendered judge prompt"


def test_caps_compare_tokens_and_usd_together():
    result = {"total_tokens": 1000, "estimated_usd": 2.5}
    assert check_caps(result, 5, 4_000_000)["within_budget"] is True
    assert check_caps(result, 1, 4_000_000)["within_budget"] is False
    assert check_caps(result, 5, 100)["within_budget"] is False
    unknown_cost = {"total_tokens": 10, "estimated_usd": None}
    assert check_caps(unknown_cost, 5, None)["within_usd"] is False
