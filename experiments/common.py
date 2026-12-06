"""Shared helpers for CoverageBench-SL5 experiments."""

from __future__ import annotations

import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from src.core.dedup import deduplicate
from src.core.threat_graph import normalize_threat
from src.evaluation.matching import match_predictions
from src.evaluation.metrics import (
    category_recall,
    coverage_curve,
    cost_summary,
    f1,
    precision,
    vector_recall,
)
from src.models.control_mapper import ControlMapper
from src.models.llm_client import LLMClient
from src.models.verifier import ThreatVerifier

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = ROOT / "results"
DEFAULT_DATA_PATH = ROOT / "data" / "rand_vectors" / "rand_38.json"
DEFAULT_SYSTEM_DESCRIPTION_PATH = ROOT / "data" / "system_description" / "notional_dc.md"


def load_ground_truth(data_path: Any = None) -> List[Dict[str, Any]]:
    path = Path(data_path) if data_path is not None else DEFAULT_DATA_PATH
    if not path.is_absolute() and not path.exists():
        cand = ROOT / path
        if cand.exists():
            path = cand
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("ground truth must be a list")
    return [dict(item) for item in data if isinstance(item, dict)]


def load_system_description(path: Any = None) -> str:
    p = Path(path) if path is not None else DEFAULT_SYSTEM_DESCRIPTION_PATH
    if not p.is_absolute() and not p.exists():
        cand = ROOT / p
        if cand.exists():
            p = cand
    return p.read_text(encoding="utf-8")


def make_client(
    provider: str = "mock",
    seed: int = 42,
    responses: Any = None,
    **kwargs: Any,
) -> LLMClient:
    return LLMClient(provider=provider, seed=seed, responses=responses, **kwargs)


def _node_to_dict(node: Any) -> Dict[str, Any]:
    return {
        "id": getattr(node, "id", ""),
        "title": getattr(node, "title", ""),
        "category": getattr(node, "category", ""),
        "asset": getattr(node, "asset", ""),
        "prerequisites": list(getattr(node, "prerequisites", []) or []),
        "capability_level": getattr(node, "capability_level", "unknown"),
        "in_scope": bool(getattr(node, "in_scope", True)),
        "sl5_controls": list(getattr(node, "sl5_controls", []) or []),
    }


def normalize_predictions(threats: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if threats is None:
        return out
    if not isinstance(threats, (list, tuple)):
        threats = [threats]
    for item in threats:
        node = normalize_threat(item)
        out.append(_node_to_dict(node))
    return out


def evaluate(
    predictions: Any,
    ground_truth: Any,
    judge: Any = None,
) -> Dict[str, Any]:
    preds = normalize_predictions(predictions)
    truth = [dict(x) for x in (ground_truth if isinstance(ground_truth, (list, tuple)) else [ground_truth]) if isinstance(x, dict)]
    match = match_predictions(preds, truth, judge=judge)
    matched = len(match.get("matches", []))
    total_pred = len(preds)
    total_truth = len(truth)
    unique_pred = len(deduplicate(preds, threshold=0.8)[0]) if preds else 0
    prec = precision(matched, total_pred)
    rec = vector_recall(matched, total_truth)
    f1_val = f1(prec, rec)
    dr = (float(total_pred - unique_pred) / float(total_pred)) if total_pred else 0.0
    cr = category_recall(match.get("matches", []), truth)
    curve = coverage_curve(match.get("matches", []), total_pred, total_truth)
    cs = cost_summary(preds)
    return {
        "total_pred": total_pred,
        "unique_pred": unique_pred,
        "matched": matched,
        "precision": prec,
        "recall": rec,
        "f1": f1_val,
        "duplicate_rate": dr,
        "category_recall": cr,
        "coverage_curve": curve,
        "cost_summary": cs,
        "unmatched_pred": len(match.get("unmatched_pred", [])),
        "unmatched_truth": len(match.get("unmatched_truth", [])),
        "judge_used": bool(match.get("judge_used", False)),
    }


def save_json(path: Any, obj: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, default=str)


def save_csv(path: Any, rows: Any, fieldnames: Optional[List[str]] = None) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows) if rows is not None else []
    if fieldnames is None:
        if rows:
            fieldnames = list(rows[0].keys())
        else:
            fieldnames = []
    with p.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def _result_metrics(result: Any) -> Dict[str, Any]:
    if isinstance(result, dict):
        if isinstance(result.get("metrics"), dict):
            return result["metrics"]
        return result
    return {}


def _result_method(result: Any, index: int = 0) -> str:
    if isinstance(result, dict):
        for key in ("method", "name", "variant"):
            if key in result and result[key] is not None:
                return str(result[key])
    return f"run_{index}"


def _import_matplotlib():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt
    except ImportError as exc:
        raise ImportError(
            "matplotlib is required for plotting; install it with 'pip install matplotlib'"
        ) from exc


def plot_coverage_curve(results: Any, path: Any) -> None:
    plt = _import_matplotlib()
    results = list(results) if results is not None else []
    fig, ax = plt.subplots()
    for idx, result in enumerate(results):
        metrics = _result_metrics(result)
        curve = metrics.get("coverage_curve", [])
        if not curve:
            continue
        xs = [entry.get("k", i + 1) for i, entry in enumerate(curve)]
        ys = [entry.get("recall", 0.0) for entry in curve]
        ax.plot(xs, ys, marker="o", label=_result_method(result, idx))
    ax.set_xlabel("k")
    ax.set_ylabel("Recall")
    ax.set_title("Coverage curve")
    if results:
        ax.legend()
    fig.tight_layout()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p)
    plt.close(fig)


def plot_category_recall(results: Any, path: Any) -> None:
    plt = _import_matplotlib()
    results = list(results) if results is not None else []
    categories: List[str] = []
    for result in results:
        metrics = _result_metrics(result)
        for cat in metrics.get("category_recall", {}).keys():
            if cat not in categories:
                categories.append(cat)
    categories = sorted(categories)
    fig, ax = plt.subplots(figsize=(max(8, len(categories) * 0.8), 5))
    if categories and results:
        x = np.arange(len(categories))
        width = 0.8 / max(1, len(results))
        for idx, result in enumerate(results):
            metrics = _result_metrics(result)
            cr = metrics.get("category_recall", {})
            vals = [float(cr.get(cat, 0.0)) for cat in categories]
            ax.bar(x + idx * width, vals, width, label=_result_method(result, idx))
        ax.set_xticks(x + (len(results) - 1) * width / 2.0)
        ax.set_xticklabels(categories, rotation=45, ha="right")
    ax.set_ylabel("Recall")
    ax.set_title("Category recall")
    ax.set_ylim(0.0, 1.05)
    if results:
        ax.legend()
    fig.tight_layout()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p)
    plt.close(fig)


def plot_precision_recall(results: Any, path: Any) -> None:
    plt = _import_matplotlib()
    results = list(results) if results is not None else []
    fig, ax = plt.subplots()
    for idx, result in enumerate(results):
        metrics = _result_metrics(result)
        ax.scatter(metrics.get("precision", 0.0), metrics.get("recall", 0.0), label=_result_method(result, idx))
        ax.annotate(
            _result_method(result, idx),
            (metrics.get("precision", 0.0), metrics.get("recall", 0.0)),
        )
    ax.set_xlabel("Precision")
    ax.set_ylabel("Recall")
    ax.set_title("Precision/recall trade-off")
    ax.set_xlim(0.0, 1.05)
    ax.set_ylim(0.0, 1.05)
    if results:
        ax.legend()
    fig.tight_layout()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p)
    plt.close(fig)
