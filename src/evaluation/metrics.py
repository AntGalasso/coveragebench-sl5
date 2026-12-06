"""Coverage and cost metrics for CoverageBench-SL5."""

from __future__ import annotations

from typing import Any, Dict, List


def vector_recall(matched_count: int, total_truth: int) -> float:
    if total_truth == 0:
        return 0.0
    return float(matched_count) / float(total_truth)


def _category_of(obj: Any) -> str:
    if isinstance(obj, dict):
        return str(obj.get("category", "unknown") or "unknown")
    return str(getattr(obj, "category", "unknown") or "unknown")


def category_recall(matches: List[Any], ground_truth: List[Any]) -> Dict[str, float]:
    truth_counts: Dict[str, int] = {}
    for t in ground_truth:
        c = _category_of(t)
        truth_counts[c] = truth_counts.get(c, 0) + 1
    matched_counts: Dict[str, int] = {c: 0 for c in truth_counts}
    for m in matches:
        truth = m.get("truth") if isinstance(m, dict) else getattr(m, "truth", None)
        c = _category_of(truth)
        if c in matched_counts:
            matched_counts[c] += 1
        else:
            matched_counts[c] = matched_counts.get(c, 0) + 1
            truth_counts[c] = truth_counts.get(c, 0)
    result: Dict[str, float] = {}
    for c, tot in truth_counts.items():
        mc = matched_counts.get(c, 0)
        result[c] = (float(mc) / float(tot)) if tot else 0.0
    return result


def precision(matched_count: int, total_pred: int) -> float:
    if total_pred == 0:
        return 0.0
    return float(matched_count) / float(total_pred)


def f1(precision_val: float, recall_val: float) -> float:
    if precision_val + recall_val == 0:
        return 0.0
    return 2.0 * precision_val * recall_val / (precision_val + recall_val)


def duplicate_rate(total_pred: int, unique_pred: int) -> float:
    if total_pred == 0:
        return 0.0
    return (float(total_pred) - float(unique_pred)) / float(total_pred)


def coverage_curve(
    matches: List[Any],
    n_predictions: int,
    total_truth: int,
) -> List[Dict[str, Any]]:
    """Recall after revealing the first k predictions.

    Built from the single batch verdict the judge already produced, so scoring a
    run costs O(1) judge calls instead of one call per prefix (knowledge.md §5.1,
    batch judging). ``pred_index`` comes from ``match_predictions``.
    """
    out: List[Dict[str, Any]] = []
    positions = [
        int(m.get("pred_index"))
        for m in matches
        if isinstance(m, dict) and m.get("pred_index") is not None
    ]
    for k in range(1, int(n_predictions) + 1):
        matched = sum(1 for pi in positions if pi < k)
        out.append({"k": k, "matched": matched, "recall": vector_recall(matched, total_truth)})
    return out


def cost_summary(records: List[Any]) -> Dict[str, Any]:
    total_tokens = 0
    total_cost = 0.0
    cost_known = True
    for r in records:
        if isinstance(r, dict):
            total_tokens += int(r.get("tokens", 0) or 0)
            if r.get("estimated_usd") is None:
                cost_known = False
            else:
                total_cost += float(r.get("estimated_usd") or 0.0)
        else:
            total_tokens += int(getattr(r, "tokens", 0) or 0)
            value = getattr(r, "estimated_usd", None)
            if value is None:
                cost_known = False
            else:
                total_cost += float(value or 0.0)
    n = len(records)
    return {
        "total_tokens": total_tokens,
        "total_cost_usd": total_cost if cost_known else None,
        "cost_known": cost_known,
        "per_vector_tokens": (float(total_tokens) / float(n)) if n else 0.0,
        "per_vector_cost_usd": (total_cost / float(n)) if (n and cost_known) else None,
    }
