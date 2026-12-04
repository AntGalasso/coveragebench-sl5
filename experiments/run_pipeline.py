"""Pipeline experiment runner for CoverageBench-SL5."""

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


def run_pipeline(
    provider: str = "mock",
    seed: int = 42,
    output_dir: Any = DEFAULT_OUTPUT_DIR,
    threshold: float = 0.6,
    no_plots: bool = False,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    dedup_threshold: float = 0.8,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    client = make_client(provider=provider, seed=seed, model=model, api_key=api_key, base_url=base_url, **kwargs)
    ground_truth = load_ground_truth()
    system_description = load_system_description()

    generator = ThreatGenerator(client, system_description=system_description, attacker_profile="nation-state", temperature=0.0)
    critic = ThreatCritic(client)

    results: List[Dict[str, Any]] = []

    # 1. gen + critic
    base = generator.generate(strategy="single-pass")
    revised = critic.revise(base, system_description=system_description, attacker_profile="nation-state")
    metrics = evaluate(revised, ground_truth, threshold=threshold)
    results.append({"method": "gen_critic", "predictions": revised, "metrics": metrics})

    # 2. gen + critic + dedup
    base2 = generator.generate(strategy="single-pass")
    revised2 = critic.revise(base2, system_description=system_description, attacker_profile="nation-state")
    deduped, _ = deduplicate(revised2, threshold=dedup_threshold)
    metrics2 = evaluate(deduped, ground_truth, threshold=threshold)
    results.append({"method": "gen_critic_dedup", "predictions": deduped, "metrics": metrics2})

    # 3. full pipeline
    base3 = generator.generate(strategy="single-pass")
    revised3 = critic.revise(base3, system_description=system_description, attacker_profile="nation-state")
    deduped3, _ = deduplicate(revised3, threshold=dedup_threshold)
    mapped = ControlMapper().map_all(deduped3)
    verified = ThreatVerifier().verify_all(mapped)
    valid_preds = verified.get("valid", mapped)
    metrics3 = evaluate(valid_preds, ground_truth, threshold=threshold)
    results.append({"method": "full_pipeline", "predictions": valid_preds, "metrics": metrics3})

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    save_json(out_dir / "pipeline_results.json", results)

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
    save_csv(out_dir / "pipeline_summary.csv", rows, fieldnames=SUMMARY_FIELDS)

    if not no_plots:
        plot_coverage_curve(results, out_dir / "coverage_curve.png")
        plot_category_recall(results, out_dir / "category_recall.png")
        plot_precision_recall(results, out_dir / "precision_recall.png")

    return results


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run threat-modeling pipelines.")
    parser.add_argument("--provider", choices=["mock", "openai", "anthropic", "local"], default="mock")
    parser.add_argument("--mock", action="store_true", help="Force mock provider.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--threshold", type=float, default=0.6)
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--model", default=None)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--dedup-threshold", type=float, default=0.8)
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    provider = "mock" if args.mock else args.provider
    try:
        run_pipeline(
            provider=provider,
            seed=args.seed,
            output_dir=args.output_dir,
            threshold=args.threshold,
            no_plots=args.no_plots,
            model=args.model,
            api_key=args.api_key,
            base_url=args.base_url,
            dedup_threshold=args.dedup_threshold,
        )
    except Exception as exc:
        print(f"run_pipeline failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
