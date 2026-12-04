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


def coverage_curve(predictions: List[Any], ground_truth: List[Any], threshold: float = 0.6) -> List[Dict[str, Any]]:
    # lazy import to avoid circular
    from .matching import match_predictions

    total_truth = len(ground_truth)
    out: List[Dict[str, Any]] = []
    for k in range(1, len(predictions) + 1):
        first_k = predictions[:k]
        # dedup implicit by id, keep first occurrence
        seen: set[str] = set()
        unique_preds: List[Any] = []
        for p in first_k:
            pid = p.get("id") if isinstance(p, dict) else getattr(p, "id", None)
            key = str(pid) if pid is not None and str(pid).strip() != "" else None
            if key is not None and key in seen:
                continue
            if key is not None:
                seen.add(key)
            unique_preds.append(p)
        res = match_predictions(unique_preds, ground_truth, threshold=threshold)
        matched = len(res["matches"])
        recall = vector_recall(matched, total_truth)
        out.append({"k": k, "matched": matched, "recall": recall})
    return out


def cost_summary(records: List[Any]) -> Dict[str, Any]:
    total_tokens = 0
    total_cost = 0.0
    for r in records:
        if isinstance(r, dict):
            total_tokens += int(r.get("tokens", 0) or 0)
            total_cost += float(r.get("cost_usd", 0.0) or 0.0)
        else:
            total_tokens += int(getattr(r, "tokens", 0) or 0)
            total_cost += float(getattr(r, "cost_usd", 0.0) or 0.0)
    n = len(records)
    return {
        "total_tokens": total_tokens,
        "total_cost_usd": total_cost,
        "per_vector_tokens": (float(total_tokens) / float(n)) if n else 0.0,
        "per_vector_cost_usd": (total_cost / float(n)) if n else 0.0,
    }
