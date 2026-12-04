import numpy as np

from src.evaluation.statistics import bootstrap_ci, paired_permutation_test


def test_bootstrap_ci_deterministic():
    vals = [1.0, 2.0, 3.0, 4.0, 5.0]
    r1 = bootstrap_ci(vals, n_bootstrap=200, seed=42)
    r2 = bootstrap_ci(vals, n_bootstrap=200, seed=42)
    assert r1 == r2
    assert r1["low"] <= r1["mean"] <= r1["high"]
    assert r1["low"] <= r1["high"]


def test_bootstrap_ci_empty():
    r = bootstrap_ci([], seed=1)
    assert r == {"mean": 0.0, "low": 0.0, "high": 0.0}


def test_permutation_deterministic():
    a = [1.0, 2.0, 3.0, 4.0]
    b = [1.1, 2.1, 3.1, 4.1]
    r1 = paired_permutation_test(a, b, n_perm=500, seed=7)
    r2 = paired_permutation_test(a, b, n_perm=500, seed=7)
    assert r1 == r2
    assert "statistic" in r1 and "p_value" in r1
    assert 0.0 <= r1["p_value"] <= 1.0


def test_permutation_empty():
    r = paired_permutation_test([], [], n_perm=10, seed=1)
    assert r["p_value"] == 1.0
