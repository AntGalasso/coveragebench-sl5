"""Shared helpers for CoverageBench-SL5 experiments."""

from __future__ import annotations

import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


import csv
import hashlib
import json
import os
import subprocess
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


SCHEMA_VERSION = "result-v1"


def file_hash(path: Any) -> Optional[str]:
    if path is None:
        return None
    p = Path(path)
    if not p.is_absolute() and not p.exists():
        cand = ROOT / p
        if cand.exists():
            p = cand
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return None


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if out.returncode == 0:
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def load_config(path: Any = None) -> Dict[str, Any]:
    p = Path(path) if path is not None else ROOT / "configs" / "experiment.yaml"
    if not p.is_absolute() and not p.exists():
        cand = ROOT / p
        if cand.exists():
            p = cand
    text = p.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover - PyYAML optional
            raise ValueError(f"config is not JSON and PyYAML is unavailable: {p}") from exc
        data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError(f"config must be a mapping: {p}")
    return data


def ground_truth_verified(records: List[Dict[str, Any]]) -> bool:
    return bool(records) and all(rec.get("verified") is True for rec in records)


def client_usage(client: Any) -> Dict[str, Any]:
    """Token/cost accounting for one run, from the budget guard when present."""
    budget = getattr(client, "budget", None)
    if budget is not None and hasattr(budget, "snapshot"):
        snap = budget.snapshot()
        return {
            "prompt_tokens": snap.get("prompt_tokens"),
            "completion_tokens": snap.get("completion_tokens"),
            "total_tokens": snap.get("total_tokens"),
            "estimated_usd": snap.get("estimated_usd"),
            "cost_known": snap.get("cost_known"),
            "calls": snap.get("calls"),
        }
    entries = list(getattr(client, "log", []) or [])
    prompt = sum(int(e.get("prompt_tokens") or 0) for e in entries)
    completion = sum(int(e.get("completion_tokens") or 0) for e in entries)
    costs = [e.get("estimated_usd") for e in entries]
    known = all(c is not None for c in costs) and bool(costs)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
        "estimated_usd": sum(float(c) for c in costs if c is not None) if known else None,
        "cost_known": known,
        "calls": len(entries),
    }


def build_metadata(
    *,
    provider: str,
    model: Optional[str],
    mock: bool,
    condition: Optional[str] = None,
    config_path: Any = None,
    prompt_hashes: Optional[Dict[str, str]] = None,
    usage: Optional[Dict[str, Any]] = None,
    ground_truth_is_verified: bool = False,
) -> Dict[str, Any]:
    """Traceability block attached to every saved record (knowledge.md §6)."""
    hashes = dict(prompt_hashes or {})
    return {
        "schema_version": SCHEMA_VERSION,
        "git_sha": git_sha(),
        "config_hash": file_hash(config_path),
        "prompt_hash": hashes.get(condition) if condition else None,
        "prompt_hashes": hashes,
        "provider": provider,
        "model": model,
        "mock": bool(mock),
        "ground_truth_verified": bool(ground_truth_is_verified),
        "token_usage": usage or {},
        "estimated_usd": (usage or {}).get("estimated_usd"),
    }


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


def run_condition_variant(
    name: str,
    condition: str,
    client: Any,
    ground_truth: List[Dict[str, Any]],
    system_description: str,
    attacker_profile: str = "nation-state",
    dedup_threshold: float = 0.8,
    judge: Any = None,
    config_path: Any = None,
) -> Dict[str, Any]:
    """Run one condition from the registry and attach provenance metadata."""
    from src.core.pipeline import RunContext
    from src.core.registry import run_condition

    ctx = RunContext(
        client=client,
        system_description=system_description,
        attacker_profile=attacker_profile,
        condition=condition,
        dedup_threshold=dedup_threshold,
    )
    predictions = run_condition(condition, ctx)
    metrics = evaluate(predictions, ground_truth, judge=judge)
    metadata = build_metadata(
        provider=getattr(client, "provider", "mock"),
        model=getattr(client, "model", None),
        mock=bool(getattr(client, "is_mock", False)),
        condition=condition,
        config_path=config_path,
        usage=client_usage(client),
        ground_truth_is_verified=ground_truth_verified(ground_truth),
    )
    return {
        "method": name,
        "condition": condition,
        "predictions": predictions,
        "metrics": metrics,
        "stages": list(ctx.notes.get("stages", [])),
        **metadata,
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
