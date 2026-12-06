"""Ablation experiment runner: each variant is a registry condition."""

from __future__ import annotations

import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from .common import (
        DEFAULT_OUTPUT_DIR,
        load_ground_truth,
        load_system_description,
        make_client,
        plot_category_recall,
        plot_coverage_curve,
        plot_precision_recall,
        run_condition_variant,
        save_csv,
        save_json,
    )
except ImportError:
    from common import (
        DEFAULT_OUTPUT_DIR,
        load_ground_truth,
        load_system_description,
        make_client,
        plot_category_recall,
        plot_coverage_curve,
        plot_precision_recall,
        run_condition_variant,
        save_csv,
        save_json,
    )

SUMMARY_FIELDS = [
    "method",
    "condition",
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


def run_ablation(
    provider: str = "mock",
    seed: int = 42,
    output_dir: Any = DEFAULT_OUTPUT_DIR,
    no_plots: bool = False,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    dedup_thresholds: Optional[List[float]] = None,
    judge: Any = None,
    config_path: Any = None,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    client = make_client(provider=provider, seed=seed, model=model, api_key=api_key, base_url=base_url, **kwargs)
    ground_truth = load_ground_truth()
    system_description = load_system_description()

    thresholds = list(dedup_thresholds) if dedup_thresholds else [0.8]
    multi = len(thresholds) > 1
    results: List[Dict[str, Any]] = []

    def add(name: str, condition: str, dedup_threshold: float) -> None:
        results.append(
            run_condition_variant(
                name,
                condition,
                client,
                ground_truth,
                system_description,
                dedup_threshold=dedup_threshold,
                judge=judge,
                config_path=config_path,
            )
        )

    add("gen_only", "C0", thresholds[0])
    add("gen_critic", "C2", thresholds[0])
    for dt in thresholds:
        suffix = f"@{dt:g}" if multi else ""
        add(f"gen_critic_dedup{suffix}", "C7", dt)
        add(f"full_pipeline{suffix}", "C6", dt)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    save_json(out_dir / "ablation_results.json", results)

    rows: List[Dict[str, Any]] = []
    for result in results:
        metrics = result["metrics"]
        cost = metrics.get("cost_summary", {})
        rows.append(
            {
                "method": result["method"],
                "condition": result["condition"],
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
    save_csv(out_dir / "ablation_summary.csv", rows, fieldnames=SUMMARY_FIELDS)

    if not no_plots:
        plot_coverage_curve(results, out_dir / "coverage_curve.png")
        plot_category_recall(results, out_dir / "category_recall.png")
        plot_precision_recall(results, out_dir / "precision_recall.png")

    return results


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run ablation studies.")
    parser.add_argument("--provider", choices=["mock", "openai", "anthropic", "local", "adaption"], default="mock")
    parser.add_argument("--mock", action="store_true", help="Force mock provider.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--model", default=None)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--dedup-thresholds", nargs="*", type=float, default=None)
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    provider = "mock" if args.mock else args.provider
    try:
        run_ablation(
            provider=provider,
            seed=args.seed,
            output_dir=args.output_dir,
            no_plots=args.no_plots,
            model=args.model,
            api_key=args.api_key,
            base_url=args.base_url,
            dedup_thresholds=args.dedup_thresholds,
        )
    except Exception as exc:
        print(f"run_ablation failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
