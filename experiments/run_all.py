"""Orchestrator for CoverageBench-SL5 experiment runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    from .run_baseline import run_baselines
    from .run_pipeline import run_pipeline
    from .run_ablation import run_ablation
    from .common import DEFAULT_OUTPUT_DIR, save_json
except ImportError:
    from run_baseline import run_baselines
    from run_pipeline import run_pipeline
    from run_ablation import run_ablation
    from common import DEFAULT_OUTPUT_DIR, save_json


def run_all(
    provider: str = "mock",
    seed: int = 42,
    output_dir: Any = DEFAULT_OUTPUT_DIR,
    threshold: float = 0.6,
    no_plots: bool = False,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    dedup_threshold: float = 0.8,
    dedup_thresholds: Optional[List[float]] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    baseline_dir = out_dir / "baseline"
    pipeline_dir = out_dir / "pipeline"
    ablation_dir = out_dir / "ablation"

    runner_files: Dict[str, List[str]] = {}
    runner_status: Dict[str, int] = {}

    try:
        run_baselines(
            provider=provider,
            seed=seed,
            output_dir=baseline_dir,
            threshold=threshold,
            no_plots=no_plots,
            model=model,
            api_key=api_key,
            base_url=base_url,
            **kwargs,
        )
        runner_status["baseline"] = 0
        runner_files["baseline"] = [
            "baseline_results.json",
            "baseline_summary.csv",
        ]
        if not no_plots:
            runner_files["baseline"].extend(
                ["coverage_curve.png", "category_recall.png", "precision_recall.png"]
            )
    except Exception as exc:
        runner_status["baseline"] = 1
        runner_files["baseline"] = [f"ERROR: {exc}"]

    try:
        run_pipeline(
            provider=provider,
            seed=seed,
            output_dir=pipeline_dir,
            threshold=threshold,
            no_plots=no_plots,
            model=model,
            api_key=api_key,
            base_url=base_url,
            dedup_threshold=dedup_threshold,
            **kwargs,
        )
        runner_status["pipeline"] = 0
        runner_files["pipeline"] = [
            "pipeline_results.json",
            "pipeline_summary.csv",
        ]
        if not no_plots:
            runner_files["pipeline"].extend(
                ["coverage_curve.png", "category_recall.png", "precision_recall.png"]
            )
    except Exception as exc:
        runner_status["pipeline"] = 1
        runner_files["pipeline"] = [f"ERROR: {exc}"]

    try:
        run_ablation(
            provider=provider,
            seed=seed,
            output_dir=ablation_dir,
            threshold=threshold,
            no_plots=no_plots,
            model=model,
            api_key=api_key,
            base_url=base_url,
            dedup_thresholds=dedup_thresholds,
            **kwargs,
        )
        runner_status["ablation"] = 0
        runner_files["ablation"] = [
            "ablation_results.json",
            "ablation_summary.csv",
        ]
        if not no_plots:
            runner_files["ablation"].extend(
                ["coverage_curve.png", "category_recall.png", "precision_recall.png"]
            )
    except Exception as exc:
        runner_status["ablation"] = 1
        runner_files["ablation"] = [f"ERROR: {exc}"]

    summary = {
        "seed": seed,
        "provider": provider,
        "threshold": threshold,
        "no_plots": no_plots,
        "runners": ["baseline", "pipeline", "ablation"],
        "runner_status": runner_status,
        "files": runner_files,
        "exit_status": 0 if all(v == 0 for v in runner_status.values()) else 1,
    }
    save_json(out_dir / "run_all_summary.json", summary)
    return summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run all CoverageBench-SL5 experiments.")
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
    parser.add_argument("--dedup-thresholds", nargs="*", type=float, default=None)
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    provider = "mock" if args.mock else args.provider
    try:
        summary = run_all(
            provider=provider,
            seed=args.seed,
            output_dir=args.output_dir,
            threshold=args.threshold,
            no_plots=args.no_plots,
            model=args.model,
            api_key=args.api_key,
            base_url=args.base_url,
            dedup_threshold=args.dedup_threshold,
            dedup_thresholds=args.dedup_thresholds,
        )
    except Exception as exc:
        print(f"run_all failed: {exc}")
        return 1
    return int(summary.get("exit_status", 0))


if __name__ == "__main__":
    raise SystemExit(main())
