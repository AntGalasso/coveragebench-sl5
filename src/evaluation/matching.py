"""Two-level matching between predicted and ground-truth threats."""

from __future__ import annotations

import re
import string
from typing import Any, Dict, List


def _get_field(obj: Any, name: str) -> str:
    if isinstance(obj, dict):
        return str(obj.get(name, "") or "")
    return str(getattr(obj, name, "") or "")


def _id_of(obj: Any) -> str:
    return _get_field(obj, "id").strip()


def normalize_key(s: Any) -> str:
    if s is None:
        s = ""
    text = str(s).lower().strip()
    text = text.translate(str.maketrans("", "", string.punctuation))
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _composite(obj: Any) -> str:
    return " ".join([_get_field(obj, "title"), _get_field(obj, "asset"), _get_field(obj, "category")])


def exact_match(pred: Any, truth: Any) -> bool:
    pid = _id_of(pred)
    tid = _id_of(truth)
    if pid and tid and pid == tid:
        return True
    # fallback: normalized title+asset key
    pk = normalize_key(" ".join([_get_field(pred, "title"), _get_field(pred, "asset")]))
    tk = normalize_key(" ".join([_get_field(truth, "title"), _get_field(truth, "asset")]))
    return pk != "" and pk == tk


def semantic_similarity(a: Any, b: Any) -> float:
    # token jaccard on title+asset+category
    def toks(o: Any) -> set:
        return set(normalize_key(_composite(o)).split())
    sa = toks(a)
    sb = toks(b)
    union = sa | sb
    base = (len(sa & sb) / len(union)) if union else 0.0
    # boost if asset equal
    asset_a = normalize_key(_get_field(a, "asset"))
    asset_b = normalize_key(_get_field(b, "asset"))
    if asset_a and asset_a == asset_b:
        base = min(1.0, base + 0.1)
    return float(base)


def match_predictions(predictions: List[Any], ground_truth: List[Any], threshold: float = 0.6) -> Dict[str, Any]:
    matches: List[Dict[str, Any]] = []
    used_pred: set[int] = set()
    used_truth: set[int] = set()

    # Level 1: exact match greedy
    for pi, p in enumerate(predictions):
        if pi in used_pred:
            continue
        for ti, t in enumerate(ground_truth):
            if ti in used_truth:
                continue
            if exact_match(p, t):
                matches.append({"pred": p, "truth": t, "score": 1.0, "level": "exact"})
                used_pred.add(pi)
                used_truth.add(ti)
                break

    # Level 2: semantic best-first among residuals
    candidates: List[tuple[float, int, int]] = []
    for pi, p in enumerate(predictions):
        if pi in used_pred:
            continue
        for ti, t in enumerate(ground_truth):
            if ti in used_truth:
                continue
            score = semantic_similarity(p, t)
            if score >= threshold:
                candidates.append((score, pi, ti))
    # sort by score desc, then pred index, then truth index
    candidates.sort(key=lambda x: (-x[0], x[1], x[2]))
    for score, pi, ti in candidates:
        if pi in used_pred or ti in used_truth:
            continue
        matches.append({"pred": predictions[pi], "truth": ground_truth[ti], "score": float(score), "level": "semantic"})
        used_pred.add(pi)
        used_truth.add(ti)

    unmatched_pred = [predictions[i] for i in range(len(predictions)) if i not in used_pred]
    unmatched_truth = [ground_truth[i] for i in range(len(ground_truth)) if i not in used_truth]
    return {
        "matches": matches,
        "unmatched_pred": unmatched_pred,
        "unmatched_truth": unmatched_truth,
    }
