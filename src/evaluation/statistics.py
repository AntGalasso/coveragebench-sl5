"""Statistical helpers: bootstrap CI and paired permutation test."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np


def bootstrap_ci(values: List[Any], n_bootstrap: int = 1000, ci: float = 0.95, seed: int = 42) -> Dict[str, float]:
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size == 0:
        return {"mean": 0.0, "low": 0.0, "high": 0.0}
    rng = np.random.default_rng(seed)
    n = arr.size
    boot_means = np.empty(n_bootstrap, dtype=float)
    for i in range(n_bootstrap):
        idx = rng.integers(0, n, size=n)
        boot_means[i] = float(np.mean(arr[idx]))
    mean = float(np.mean(arr))
    alpha = 1.0 - float(ci)
    low_q = 100.0 * (alpha / 2.0)
    high_q = 100.0 * (1.0 - alpha / 2.0)
    low = float(np.percentile(boot_means, low_q))
    high = float(np.percentile(boot_means, high_q))
    return {"mean": mean, "low": low, "high": high}


def paired_permutation_test(a: List[Any], b: List[Any], n_perm: int = 10000, seed: int = 42) -> Dict[str, float]:
    a_arr = np.asarray(a, dtype=float).ravel()
    b_arr = np.asarray(b, dtype=float).ravel()
    if a_arr.size == 0 or b_arr.size == 0:
        return {"statistic": 0.0, "p_value": 1.0}
    n = min(a_arr.size, b_arr.size)
    a_arr = a_arr[:n]
    b_arr = b_arr[:n]
    diffs = a_arr - b_arr
    observed = float(np.mean(diffs))
    rng = np.random.default_rng(seed)
    count = 0
    for _ in range(n_perm):
        signs = rng.choice(np.array([-1.0, 1.0]), size=n)
        perm_stat = float(np.mean(diffs * signs))
        if abs(perm_stat) >= abs(observed):
            count += 1
    p_value = float((count + 1) / (n_perm + 1))
    return {"statistic": observed, "p_value": p_value}
