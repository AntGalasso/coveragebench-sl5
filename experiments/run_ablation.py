"""Ablation experiment runner for CoverageBench-SL5."""

from __future__ import annotations

import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.dedup import deduplicate
from src.models.critic import ThreatCritic
from src.models.generator import ThreatGenerator
from src.models.control_mapper import ControlMapper
from src.models.verifier import ThreatVerifier

try:
    from .common import (
    DEFAULT_OUTPUT_DIR,
    evaluate,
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
        evaluate,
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


def _run_variant(
    name: str,
    generator: ThreatGenerator,
    critic: ThreatCritic,
    ground_truth: List[Dict[str, Any]],
    system_description: str,
    threshold: float,
    dedup_threshold: float,
    full: bool = False,
    critic_enabled: bool = False,
    dedup_enabled: bool = False,
) -> Dict[str, Any]:
    predictions = generator.generate(strategy="single-pass")
    if critic_enabled:
        predictions = critic.revise(predictions, system_description=system_description, attacker_profile="nation-state")
    if dedup_enabled:
        predictions, _ = deduplicate(predictions, threshold=dedup_threshold)
    if full:
        predictions = ControlMapper().map_all(predictions)
        verified = ThreatVerifier().verify_all(predictions)
        predictions = verified.get("valid", predictions)
    metrics = evaluate(predictions, ground_truth, threshold=threshold)
    return {"method": name, "predictions": predictions, "metrics": metrics}


def run_ablation(
    provider: str = "mock",
    seed: int = 42,
    output_dir: Any = DEFAULT_OUTPUT_DIR,
    threshold: float = 0.6,
    no_plots: bool = False,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    dedup_thresholds: Optional[List[float]] = None,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    client = make_client(provider=provider, seed=seed, model=model, api_key=api_key, base_url=base_url, **kwargs)
    ground_truth = load_ground_truth()
    system_description = load_system_description()

    if not dedup_thresholds:
        dedup_thresholds = [0.8]

    generator = ThreatGenerator(client, system_description=system_description, attacker_profile="nation-state", temperature=0.0)
    critic = ThreatCritic(client)

    results: List[Dict[str, Any]] = []

    # gen_only
    results.append(
        _run_variant(
            "gen_only",
            generator,
            critic,
            ground_truth,
            system_description,
            threshold,
            dedup_thresholds[0],
            full=False,
            critic_enabled=False,
            dedup_enabled=False,
        )
    )

    # gen_critic
    results.append(
        _run_variant(
            "gen_critic",
            generator,
            critic,
            ground_truth,
            system_description,
            threshold,
            dedup_thresholds[0],
            full=False,
            critic_enabled=True,
            dedup_enabled=False,
        )
    )

    multi = len(dedup_thresholds) > 1
    for dt in dedup_thresholds:
        suffix = f"@{dt:g}" if multi else ""
        results.append(
            _run_variant(
                f"gen_critic_dedup{suffix}",
                generator,
                critic,
                ground_truth,
                system_description,
                threshold,
                dt,
                full=False,
                critic_enabled=True,
                dedup_enabled=True,
            )
        )
        results.append(
            _run_variant(
                f"full_pipeline{suffix}",
                generator,
                critic,
                ground_truth,
                system_description,
                threshold,
                dt,
                full=True,
                critic_enabled=True,
                dedup_enabled=True,
            )
        )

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
                "total_pred": metrics.get("total_pred", 0),
                "unique_pred": metrics.get("unique_pred", 0),
                "matched": metrics.get("matched", 0),
                "precision": metrics.get("precision", 0.0),
                "recall": metrics.get("recall", 0.0),
                "f1": metrics.get("f1", 0.0),
                "duplicate_rate": metrics.get("duplicate_rate", 0.0),
                "total_tokens": cost.get("total_tokens", 0),
                "total_cost_usd": cost.get("total_cost_usd", 0.0),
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
    parser.add_argument("--provider", choices=["mock", "openai", "anthropic", "local"], default="mock")
    parser.add_argument("--mock", action="store_true", help="Force mock provider.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--threshold", type=float, default=0.6)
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
            threshold=args.threshold,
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
