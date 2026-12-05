"""Live experiment runner for CoverageBench-SL5.

A live run without credentials FAILS. There is no silent fallback to the mock
provider (knowledge.md §1.5): a run labelled "live" must never quietly produce
placeholder results.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


import argparse
from typing import Any, Dict, List, Optional

try:
    from .common import DEFAULT_OUTPUT_DIR
except ImportError:
    from common import DEFAULT_OUTPUT_DIR

try:
    from .run_pipeline import run_pipeline
except ImportError:
    from run_pipeline import run_pipeline

_ENV_KEYS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


class MissingCredentialError(RuntimeError):
    """Raised when a live provider cannot run because its environment key is unset."""


def _resolve_provider(
    provider: str,
    mock: bool = False,
    api_key: Optional[str] = None,
) -> str:
    """Return the provider to use, or raise. Never downgrade to mock."""
    if mock:
        return "mock"
    provider = (provider or "mock").lower()
    if provider == "mock":
        return "mock"
    if provider in _ENV_KEYS:
        key = api_key or os.environ.get(_ENV_KEYS[provider])
        if not key:
            raise MissingCredentialError(
                f"provider '{provider}' requires {_ENV_KEYS[provider]} to be set; "
                "refusing to fall back to mock (knowledge.md §1.5). "
                "Set the variable, or pass --mock explicitly if you really want mock output."
            )
    return provider


def run_live(
    provider: str = "mock",
    seed: int = 42,
    output_dir: Any = DEFAULT_OUTPUT_DIR,
    threshold: float = 0.6,
    no_plots: bool = False,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    dedup_threshold: float = 0.8,
    mock: bool = False,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    effective = _resolve_provider(provider, mock=mock, api_key=api_key)
    results = run_pipeline(
        provider=effective,
        seed=seed,
        output_dir=output_dir,
        threshold=threshold,
        no_plots=no_plots,
        model=model,
        api_key=api_key,
        base_url=base_url,
        dedup_threshold=dedup_threshold,
        **kwargs,
    )

    out_dir = Path(output_dir)
    # Alias outputs as live_*.
    for src_name, dst_name in (
        ("pipeline_results.json", "live_results.json"),
        ("pipeline_summary.csv", "live_summary.csv"),
    ):
        src = out_dir / src_name
        dst = out_dir / dst_name
        if src.exists():
            try:
                shutil.copyfile(src, dst)
            except OSError:
                pass
    return results


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run live threat-modeling pipeline.")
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
    try:
        run_live(
            provider=args.provider,
            seed=args.seed,
            output_dir=args.output_dir,
            threshold=args.threshold,
            no_plots=args.no_plots,
            model=args.model,
            api_key=args.api_key,
            base_url=args.base_url,
            dedup_threshold=args.dedup_threshold,
            mock=args.mock,
        )
    except Exception as exc:
        print(f"run_live failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
