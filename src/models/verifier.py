"""Threat verification helpers for CoverageBench-SL5."""

from __future__ import annotations

from typing import Any, Dict, List

from src.evaluation.matching import match_predictions


def _get(threat: Any, field: str) -> Any:
    if isinstance(threat, dict):
        return threat.get(field, None)
    return getattr(threat, field, None)


def verify_threat(threat: Any) -> dict:
    errors: List[str] = []
    # required fields present and non-empty
    for field in ("id", "title", "category", "asset"):
        val = _get(threat, field)
        if val is None:
            errors.append(f"missing required field: {field}")
        else:
            s = val if not isinstance(val, str) else val.strip()
            if isinstance(val, str):
                if val.strip() == "":
                    errors.append(f"empty value for field: {field}")
            else:
                if str(val).strip() == "":
                    errors.append(f"empty value for field: {field}")

    # in_scope must be bool
    in_scope = _get(threat, "in_scope")
    if not isinstance(in_scope, bool):
        errors.append("in_scope must be a bool")

    # sl5_controls non-empty list
    controls = _get(threat, "sl5_controls")
    if not isinstance(controls, list) or len(controls) == 0:
        errors.append("sl5_controls must be a non-empty list")
    else:
        for c in controls:
            if not (isinstance(c, str) and c.strip()):
                errors.append("sl5_controls contains empty value")
                break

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
        preds = list(threats) if not isinstance(threats, (list, tuple, str, bytes)) else list(threats) if isinstance(threats, (list, tuple)) else [threats]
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
