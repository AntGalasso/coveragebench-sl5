"""Baseline experiment runner for CoverageBench-SL5."""

from __future__ import annotations

import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.attack_tree import AttackTree
from src.models.generator import ThreatGenerator

try:
    from .common import (
        DEFAULT_OUTPUT_DIR,
        build_metadata,
        client_usage,
        evaluate,
        ground_truth_verified,
        load_ground_truth,
        load_system_description,
        make_client,
        plot_category_recall,
        plot_coverage_curve,
        plot_precision_recall,
        save_csv,
        save_json,
    )
except ImportError:
    from common import (
        DEFAULT_OUTPUT_DIR,
        build_metadata,
        client_usage,
        evaluate,
        ground_truth_verified,
        load_ground_truth,
        load_system_description,
        make_client,
        plot_category_recall,
        plot_coverage_curve,
        plot_precision_recall,
        save_csv,
        save_json,
    )

SUMMARY_FIELDS = [
    "method",
    "total_pred",
    "unique_pred",
    "matched",
    "precision",
    "recall",
    "f1",
    "duplicate_rate",
    "total_tokens",
    "total_cost_usd",
]


def run_baselines(
    provider: str = "mock",
    seed: int = 42,
    output_dir: Any = DEFAULT_OUTPUT_DIR,
    no_plots: bool = False,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    judge: Any = None,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    client = make_client(provider=provider, seed=seed, model=model, api_key=api_key, base_url=base_url, **kwargs)
    ground_truth = load_ground_truth()
    system_description = load_system_description()

    methods = [
        ("stride", "stride"),
        ("attack_tree", "attack-tree"),
        ("checklist", "checklist"),
    ]

    results: List[Dict[str, Any]] = []
    for method, strategy in methods:
        generator = ThreatGenerator(client, system_description=system_description, attacker_profile="nation-state", temperature=0.0)
        predictions = generator.generate(strategy=strategy)
        if strategy == "attack-tree":
            try:
                AttackTree.from_threats(predictions)
            except Exception:
                pass
        metrics = evaluate(predictions, ground_truth, judge=judge)
        metadata = build_metadata(
            provider=getattr(client, "provider", "mock"),
            model=getattr(client, "model", None),
            mock=bool(getattr(client, "is_mock", False)),
            usage=client_usage(client),
            ground_truth_is_verified=ground_truth_verified(ground_truth),
        )
        results.append({"method": method, "predictions": predictions, "metrics": metrics, **metadata})

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    save_json(out_dir / "baseline_results.json", results)

    rows: List[Dict[str, Any]] = []
    for result in results:
        metrics = result["metrics"]
        cost = metrics.get("cost_summary", {})
        rows.append(
            {
                "method": result["method"],
                "total_pred": metrics.get("total_pred", 0),
                "unique_pred": metrics.get("unique_pred", 0),
                "matched": metrics.get("matched", 0),
                "precision": metrics.get("precision", 0.0),
                "recall": metrics.get("recall", 0.0),
                "f1": metrics.get("f1", 0.0),
                "duplicate_rate": metrics.get("duplicate_rate", 0.0),
                "total_tokens": cost.get("total_tokens", 0),
                "total_cost_usd": cost.get("total_cost_usd"),
            }
        )
    save_csv(out_dir / "baseline_summary.csv", rows, fieldnames=SUMMARY_FIELDS)

    if not no_plots:
        plot_coverage_curve(results, out_dir / "coverage_curve.png")
        plot_category_recall(results, out_dir / "category_recall.png")
        plot_precision_recall(results, out_dir / "precision_recall.png")

    return results


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run baseline threat-modeling methods.")
    parser.add_argument("--provider", choices=["mock", "openai", "anthropic", "local"], default="mock")
    parser.add_argument("--mock", action="store_true", help="Force mock provider.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--model", default=None)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--base-url", default=None)
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    provider = "mock" if args.mock else args.provider
    try:
        run_baselines(
            provider=provider,
            seed=args.seed,
            output_dir=args.output_dir,
            no_plots=args.no_plots,
            model=args.model,
            api_key=args.api_key,
            base_url=args.base_url,
        )
    except Exception as exc:
        print(f"run_baseline failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
