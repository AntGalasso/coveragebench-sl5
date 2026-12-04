from src.evaluation.metrics import (
    vector_recall, category_recall, precision, f1, duplicate_rate,
    coverage_curve, cost_summary,
)


def test_vector_recall():
    assert vector_recall(3, 10) == 0.3
    assert vector_recall(0, 0) == 0.0


def test_precision_f1():
    assert precision(4, 5) == 0.8
    assert precision(0, 0) == 0.0
    assert abs(f1(0.8, 0.6) - 0.6857142857) < 1e-9
    assert f1(0, 0) == 0.0


def test_category_recall():
    matches = [{"truth": {"category": "A"}}, {"truth": {"category": "A"}}]
    truth = [{"category": "A"}, {"category": "A"}, {"category": "B"}]
    cr = category_recall(matches, truth)
    assert abs(cr["A"] - 2/2) < 1e-9 or cr["A"] == 1.0
    assert cr["B"] == 0.0
    # A had 2 truth? Actually truth A count 2 -> recall 1.0
    assert cr["A"] == 1.0


def test_duplicate_rate():
    assert duplicate_rate(10, 8) == 0.2
    assert duplicate_rate(0, 0) == 0.0


def test_coverage_curve():
    preds = [{"id": "V001"}, {"id": "V001"}, {"id": "V002"}]
    truth = [{"id": "V001"}, {"id": "V002"}, {"id": "V003"}]
    cc = coverage_curve(preds, truth, threshold=0.6)
    assert len(cc) == 3
    # after k=1 matched 1
    assert cc[0]["k"] == 1 and cc[0]["matched"] == 1
    # dedup implicit: k=2 same unique count
    assert cc[1]["matched"] == 1
    # k=3 matched 2
    assert cc[2]["matched"] == 2
    assert cc[2]["recall"] == 2/3


def test_cost_summary():
    records = [{"tokens": 10, "cost_usd": 0.1}, {"tokens": 20, "cost_usd": 0.2}]
    cs = cost_summary(records)
    assert cs["total_tokens"] == 30
    assert abs(cs["total_cost_usd"] - 0.3) < 1e-9
    assert cs["per_vector_tokens"] == 15.0
    assert abs(cs["per_vector_cost_usd"] - 0.15) < 1e-9
