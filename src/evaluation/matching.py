"""Judge-based matching between predicted and ground-truth threats.

knowledge.md §5.1 forbids two things this module used to do:

* comparing vector identifiers (``V001``..``V038``): 38 junk threats that only
  shared the id of the ground truth scored recall 1.0 against it;
* lexical token-overlap similarity: a surface-form heuristic that silently
decides coverage without measuring anything.

Every verdict now comes from an explicit judge object. If no judge is supplied
nothing is matched and the result says so (``judge_used: False``): the absence
of a judge must never be converted into a silent heuristic.

A judge is any callable with the signature::

    judge(predictions, ground_truth) -> {pred_index: [truth_index, ...]}

Indices, not identifiers. ``src/evaluation/judge.py`` implements the batch LLM
judge; tests use tiny deterministic stubs.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Protocol, Sequence


class Judge(Protocol):
    """Return, for each matched prediction index, the ground-truth indices it covers."""

    def __call__(
        self,
        predictions: Sequence[Any],
        ground_truth: Sequence[Any],
    ) -> Mapping[int, Iterable[int]]:  # pragma: no cover - protocol
        ...


def _field(obj: Any, name: str) -> str:
    if isinstance(obj, dict):
        return str(obj.get(name, "") or "")
    return str(getattr(obj, name, "") or "")


def _clean_verdicts(
    raw: Any,
    n_predictions: int,
    n_truth: int,
) -> Dict[int, List[int]]:
    """Validate a judge's raw output into ``{pred_index: [truth_index, ...]}``.

    Anything outside ``range`` or of the wrong type is dropped: a malformed
    verdict must not be able to inflate coverage.
    """
    out: Dict[int, List[int]] = {}
    if not isinstance(raw, Mapping):
        return out
    for key, values in raw.items():
        try:
            pi = int(key)
        except (TypeError, ValueError):
            continue
        if pi < 0 or pi >= n_predictions:
            continue
        if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
            continue
        hits: List[int] = []
        for value in values:
            try:
                ti = int(value)
            except (TypeError, ValueError):
                continue
            if 0 <= ti < n_truth and ti not in hits:
                hits.append(ti)
        if hits:
            out[pi] = sorted(hits)
    return out


def match_predictions(
    predictions: Sequence[Any],
    ground_truth: Sequence[Any],
    judge: Optional[Judge] = None,
) -> Dict[str, Any]:
    """Match predictions to ground truth using only the supplied judge.

    One-to-one greedy assignment in prediction order: each truth vector can be
    covered by at most one prediction, and each prediction covers at most one
    truth vector (the first still-unused index the judge named).
    """
    preds = list(predictions or [])
    truth = list(ground_truth or [])
    matches: List[Dict[str, Any]] = []

    if judge is None:
        return {
            "matches": [],
            "unmatched_pred": preds,
            "unmatched_truth": truth,
            "judge_used": False,
            "verdicts": {},
        }

    verdicts = _clean_verdicts(judge(preds, truth), len(preds), len(truth))
    used_truth: set[int] = set()
    used_pred: set[int] = set()
    for pi in sorted(verdicts):
        if pi in used_pred:
            continue
        for ti in verdicts[pi]:
            if ti in used_truth:
                continue
            matches.append(
                {
                    "pred": preds[pi],
                    "truth": truth[ti],
                    "pred_index": pi,
                    "truth_index": ti,
                    "score": 1.0,
                    "level": "judge",
                }
            )
            used_pred.add(pi)
            used_truth.add(ti)
            break

    return {
        "matches": matches,
        "unmatched_pred": [p for i, p in enumerate(preds) if i not in used_pred],
        "unmatched_truth": [t for i, t in enumerate(truth) if i not in used_truth],
        "judge_used": True,
        "verdicts": verdicts,
    }


def prediction_label(obj: Any, index: int) -> str:
    """Human-readable label for logs and adjudication CSVs (never used for matching)."""
    title = _field(obj, "title").strip()
    return title or f"prediction-{index}"
