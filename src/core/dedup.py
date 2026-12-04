"""Normalization and semantic deduplication helpers."""

from __future__ import annotations

import re
import string
from typing import Any, List, Tuple


def normalize_text(s: Any) -> str:
    if s is None:
        s = ""
    text = str(s).lower().strip()
    # remove punctuation
    text = text.translate(str.maketrans("", "", string.punctuation))
    # collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def tokenize(s: Any) -> List[str]:
    return normalize_text(s).split()


def _to_token_set(x: Any) -> set:
    if isinstance(x, str):
        return set(tokenize(x))
    if isinstance(x, (list, tuple, set)):
        out = set()
        for item in x:
            if isinstance(item, str):
                out.update(tokenize(item))
            else:
                out.add(str(item).lower())
        return out
    # dict / object with fields
    if isinstance(x, dict):
        parts = [x.get("title", ""), x.get("asset", ""), x.get("category", "")]
        return set(tokenize(" ".join(str(p) for p in parts)))
    # duck-typed
    if hasattr(x, "title") or hasattr(x, "asset") or hasattr(x, "category"):
        parts = [getattr(x, "title", ""), getattr(x, "asset", ""), getattr(x, "category", "")]
        return set(tokenize(" ".join(str(p) for p in parts)))
    return set(tokenize(str(x)))


def jaccard_similarity(a: Any, b: Any) -> float:
    sa = _to_token_set(a)
    sb = _to_token_set(b)
    union = sa | sb
    if not union:
        return 0.0
    return len(sa & sb) / len(union)


def _composite_text(x: Any) -> str:
    if isinstance(x, dict):
        return " ".join(str(x.get(k, "")) for k in ("title", "asset", "category"))
    if hasattr(x, "title") or hasattr(x, "asset") or hasattr(x, "category"):
        return " ".join(str(getattr(x, k, "")) for k in ("title", "asset", "category"))
    return str(x)


def text_similarity(a: Any, b: Any) -> float:
    return jaccard_similarity(_composite_text(a), _composite_text(b))


def deduplicate(threats: List[Any], threshold: float = 0.8) -> Tuple[List[Any], List[List[int]]]:
    kept: List[Any] = []
    groups: List[List[int]] = []
    for i, t in enumerate(threats):
        matched_idx = None
        for gi, rep in enumerate(kept):
            if text_similarity(t, rep) >= threshold:
                matched_idx = gi
                break
        if matched_idx is None:
            kept.append(t)
            groups.append([])
        else:
            groups[matched_idx].append(i)
    return kept, groups


def duplicate_rate(total: int, unique: int) -> float:
    if total == 0:
        return 0.0
    return (total - unique) / total
