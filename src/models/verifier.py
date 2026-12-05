"""Threat verification helpers for CoverageBench-SL5.

This is NOT a validity judge (knowledge.md §5.3). It checks prerequisites and
internal consistency only. It no longer requires `sl5_controls`: real SL5
control identifiers are not in this repository, so demanding one forced the
pipeline to invent codes.
"""

from __future__ import annotations

from typing import Any, Dict, List

from src.evaluation.matching import match_predictions


def _get(threat: Any, field: str) -> Any:
    if isinstance(threat, dict):
        return threat.get(field, None)
    return getattr(threat, field, None)


def verify_threat(threat: Any) -> dict:
    errors: List[str] = []

    # Required descriptive fields present and non-empty.
    for field in ("id", "title", "category", "asset"):
        val = _get(threat, field)
        if val is None:
            errors.append(f"missing required field: {field}")
        elif str(val).strip() == "":
            errors.append(f"empty value for field: {field}")

    # in_scope must be a bool.
    in_scope = _get(threat, "in_scope")
    if not isinstance(in_scope, bool):
        errors.append("in_scope must be a bool")

    # Prerequisites must be an explicit, non-empty list (a threat with no
    # prerequisite is not an attack path; it is a slogan).
    prereq = _get(threat, "prerequisites")
    if not isinstance(prereq, list):
        errors.append("prerequisites must be a list")
    elif len(prereq) == 0:
        errors.append("prerequisites must be a non-empty list")
    elif any(not (isinstance(p, str) and p.strip()) for p in prereq):
        errors.append("prerequisites contains an empty value")

    # Control identifiers are optional; if present they must be sane strings.
    controls = _get(threat, "sl5_controls")
    if controls is not None:
        if not isinstance(controls, list):
            errors.append("sl5_controls must be a list when present")
        elif any(not (isinstance(c, str) and c.strip()) for c in controls):
            errors.append("sl5_controls contains an empty value")

    return {"valid": len(errors) == 0, "errors": errors}


def verify_threats(threats: Any) -> dict:
    valid: List[Any] = []
    invalid: List[Any] = []
    errors: Dict[str, List[str]] = {}
    if not isinstance(threats, (list, tuple)):
        threats = [threats] if threats is not None else []
    for idx, t in enumerate(threats):
        res = verify_threat(t)
        if res["valid"]:
            valid.append(t)
        else:
            invalid.append(t)
            tid = _get(t, "id")
            key = str(tid).strip() if tid is not None and str(tid).strip() != "" else str(idx)
            errors[key] = list(res["errors"])
    return {"valid": valid, "invalid": invalid, "errors": errors}


class ThreatVerifier:
    def __init__(self) -> None:
        pass

    def verify(self, threat: Any) -> dict:
        return verify_threat(threat)

    def verify_all(self, threats: Any) -> dict:
        return verify_threats(threats)

    def verify_coverage(
        self,
        threats: Any,
        ground_truth: Any,
        threshold: float = 0.6,
    ) -> dict:
        preds = list(threats) if isinstance(threats, (list, tuple)) else [threats]
        truth = list(ground_truth) if isinstance(ground_truth, (list, tuple)) else [ground_truth]
        res = match_predictions(preds, truth, threshold=threshold)
        matched = len(res.get("matches", []))
        total_truth = len(truth)
        total_pred = len(preds)
        from src.evaluation.metrics import vector_recall, precision, f1

        recall = vector_recall(matched, total_truth)
        prec = precision(matched, total_pred)
        return {
            "matches": res.get("matches", []),
            "unmatched_pred": res.get("unmatched_pred", []),
            "unmatched_truth": res.get("unmatched_truth", []),
            "matched": matched,
            "total_pred": total_pred,
            "total_truth": total_truth,
            "recall": recall,
            "precision": prec,
            "f1": f1(prec, recall),
        }
