from src.evaluation.matching import normalize_key, exact_match, semantic_similarity, match_predictions


def test_normalize_key():
    assert normalize_key("  Hello, World!! ") == "hello world"


def test_exact_match_by_id():
    a = {"id": "V001", "title": "x", "asset": "y"}
    b = {"id": "V001", "title": "different", "asset": "z"}
    assert exact_match(a, b) is True


def test_exact_match_by_title_asset():
    a = {"id": "A", "title": "T", "asset": "X"}
    b = {"id": "B", "title": "T", "asset": "X"}
    assert exact_match(a, b) is True


def test_semantic_similarity_boost():
    a = {"title": "exploit vuln", "asset": "cluster", "category": "RUC"}
    b = {"title": "different", "asset": "cluster", "category": "RUC"}
    s = semantic_similarity(a, b)
    assert s >= 0.1  # boost for same asset


def test_match_predictions_two_level():
    preds = [
        {"id": "V001", "title": "t1", "asset": "a1", "category": "C1"},
        {"id": "P2", "title": "semantically close title", "asset": "a2", "category": "C2"},
    ]
    truth = [
        {"id": "V001", "title": "t1", "asset": "a1", "category": "C1"},
        {"id": "T2", "title": "semantically close title", "asset": "a2", "category": "C2"},
    ]
    res = match_predictions(preds, truth, threshold=0.6)
    assert len(res["matches"]) == 2
    levels = {m["level"] for m in res["matches"]}
    assert "exact" in levels
    assert res["unmatched_pred"] == []
    assert res["unmatched_truth"] == []


def test_match_predictions_unmatched():
    preds = [{"id": "X", "title": "nope", "asset": "z", "category": "C"}]
    truth = [{"id": "Y", "title": "other", "asset": "w", "category": "D"}]
    res = match_predictions(preds, truth, threshold=0.9)
    assert res["matches"] == []
    assert len(res["unmatched_pred"]) == 1
    assert len(res["unmatched_truth"]) == 1
