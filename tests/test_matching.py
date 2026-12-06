"""Matching must never look at vector ids or lexical similarity (knowledge.md §5.1)."""

import json
from pathlib import Path

import pytest

from src.evaluation.judge import BatchJudge
from src.evaluation.matching import match_predictions
from src.models.llm_client import LLMClient

ROOT = Path(__file__).resolve().parents[1]
GT_PATH = ROOT / "data" / "rand_vectors" / "rand_38.json"


def _null_judge(predictions, ground_truth):
    """A judge that recognises nothing."""
    return {}


def _title_judge(predictions, ground_truth):
    """Deterministic stub: same normalised title means same threat."""
    verdicts = {}
    for i, pred in enumerate(predictions):
        key = str(pred.get("title", "")).strip().lower()
        if not key:
            continue
        hits = [
            j
            for j, truth in enumerate(ground_truth)
            if str(truth.get("title", "")).strip().lower() == key
        ]
        if hits:
            verdicts[i] = hits
    return verdicts


def _ground_truth():
    return json.loads(GT_PATH.read_text(encoding="utf-8"))


def test_no_judge_matches_nothing():
    preds = [{"id": "V001", "title": "same", "asset": "a", "category": "c"}]
    truth = [{"id": "V001", "title": "same", "asset": "a", "category": "c"}]
    res = match_predictions(preds, truth, judge=None)
    assert res["matches"] == []
    assert res["judge_used"] is False
    assert len(res["unmatched_pred"]) == 1
    assert len(res["unmatched_truth"]) == 1


def test_shared_ids_do_not_match_junk():
    """Regression for the hotfix: 38 junk threats carrying V001-V038 scored recall 1.0."""
    truth = _ground_truth()
    junk = [
        {
            "id": rec["id"],
            "title": f"junk threat {i}",
            "asset": "junk asset",
            "category": "junk category",
            "prerequisites": ["junk"],
        }
        for i, rec in enumerate(truth)
    ]
    res = match_predictions(junk, truth, judge=_title_judge)
    matched = len(res["matches"])
    recall = matched / len(truth)
    precision = matched / len(junk)
    assert recall == 0.0
    assert precision == 0.0
    assert all(m["level"] == "judge" for m in res["matches"])


def test_judge_can_match_semantically_equal_text_with_different_ids():
    preds = [{"id": "P1", "title": "Steal weights", "asset": "x", "category": "y"}]
    truth = [{"id": "V001", "title": "steal WEIGHTS", "asset": "z", "category": "w"}]
    res = match_predictions(preds, truth, judge=_title_judge)
    assert len(res["matches"]) == 1
    assert res["matches"][0]["pred_index"] == 0
    assert res["matches"][0]["truth_index"] == 0
    assert res["judge_used"] is True


def test_one_to_one_assignment():
    preds = [{"title": "a"}, {"title": "a"}]
    truth = [{"title": "a"}]

    def judge(predictions, ground_truth):
        return {0: [0], 1: [0]}

    res = match_predictions(preds, truth, judge=judge)
    assert len(res["matches"]) == 1
    assert len(res["unmatched_pred"]) == 1


def test_malformed_verdicts_are_dropped():
    preds = [{"title": "a"}, {"title": "b"}]
    truth = [{"title": "a"}]

    def bad_judge(predictions, ground_truth):
        return {0: [99], 7: [0], "x": [0], 1: ["nope"]}

    res = match_predictions(preds, truth, judge=bad_judge)
    assert res["matches"] == []


def test_verdicts_do_not_depend_on_ids():
    """Renaming every id must not change the verdicts."""
    truth = _ground_truth()
    preds = [{"id": "X", "title": t["title"]} for t in truth]
    renamed = [{"id": "Y", "title": t["title"]} for t in truth]
    a = match_predictions(preds, truth, judge=_null_judge)
    b = match_predictions(renamed, truth, judge=_null_judge)
    assert len(a["matches"]) == len(b["matches"]) == 0


def test_identical_titles_with_matching_verdict_gives_full_recall():
    truth = _ground_truth()
    preds = [{"title": t["title"]} for t in truth]
    res = match_predictions(preds, truth, judge=_title_judge)
    assert len(res["matches"]) == 38


# --------------------------------------------------------------------------- #
# Batch judge controls (PREREG section 7)


def _judge_with_response(verdicts, **kwargs):
    client = LLMClient(provider="mock", responses={"coverage judge": json.dumps(verdicts)})
    return BatchJudge(client, prompt_text="You are a strict coverage judge.\n{{CANDIDATES}}\n{{GROUND_TRUTH}}", **kwargs)


def test_oracle_judge_reaches_full_recall():
    truth = _ground_truth()
    verdicts = {f"T{i}": [f"G{i}"] for i in range(1, len(truth) + 1)}
    judge = _judge_with_response(verdicts)
    res = match_predictions(truth, truth, judge=judge)
    assert len(res["matches"]) == len(truth)
    assert len(res["matches"]) / len(truth) == 1.0


def test_null_judge_gives_zero_recall():
    truth = _ground_truth()
    judge = _judge_with_response({})
    res = match_predictions(truth, truth, judge=judge)
    assert res["matches"] == []
    assert len(res["matches"]) / len(truth) == 0.0


def test_judge_cache_is_idempotent(tmp_path):
    truth = _ground_truth()[:3]
    verdicts = {"T1": ["G1"]}
    judge = _judge_with_response(verdicts, cache_dir=tmp_path / "judge-cache")
    first = judge(truth, truth)
    calls_after_first = judge.calls
    second = judge(truth, truth)
    assert first == second == {0: [0]}
    assert judge.calls == calls_after_first
    assert judge.cache_hits == 1


def test_judge_ignores_malformed_verdicts():
    truth = _ground_truth()[:3]
    judge = _judge_with_response({"T1": ["G99"], "bogus": ["G1"], "T2": "G1"})
    assert judge(truth, truth) == {}


def test_judge_refuses_same_model_family():
    client = LLMClient(provider="mock", model="same-model")
    with pytest.raises(ValueError):
        BatchJudge(client, judge_model="same-model", generator_model="same-model")


def test_judge_prompt_contains_numbered_items():
    truth = _ground_truth()[:2]
    judge = _judge_with_response({})
    prompt = judge.build_prompt(truth, truth)
    assert "T1:" in prompt and "G2:" in prompt
    assert "{{CANDIDATES}}" not in prompt
