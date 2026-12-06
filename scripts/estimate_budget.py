#!/usr/bin/env python3
"""Estimate a grid's token and USD cost from explicit per-call numbers.

No default token counts and no built-in price table: both are inputs the
operator must supply (prices from their provider account). Without prices the
cost is reported as ``null`` rather than guessed.

    python scripts/estimate_budget.py --runs 9 --calls-per-run 3 \
        --prompt-tokens 1200 --completion-tokens 500 \
        --price-in 0.15 --price-out 0.60
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Dict, Optional


def estimate(
    runs: int,
    calls_per_run: int,
    prompt_tokens: int,
    completion_tokens: int,
    price_in: Optional[float] = None,
    price_out: Optional[float] = None,
) -> Dict[str, Any]:
    if runs < 0 or calls_per_run < 0 or prompt_tokens < 0 or completion_tokens < 0:
        raise ValueError("runs, calls_per_run and token counts must be non-negative")
    calls = int(runs) * int(calls_per_run)
    prompt_total = calls * int(prompt_tokens)
    completion_total = calls * int(completion_tokens)
    cost_known = price_in is not None and price_out is not None
    cost = None
    if cost_known:
        cost = prompt_total * float(price_in) / 1e6 + completion_total * float(price_out) / 1e6
    return {
        "runs": int(runs),
        "calls_per_run": int(calls_per_run),
        "calls": calls,
        "prompt_tokens_per_call": int(prompt_tokens),
        "completion_tokens_per_call": int(completion_tokens),
        "prompt_tokens_total": prompt_total,
        "completion_tokens_total": completion_total,
        "total_tokens": prompt_total + completion_total,
        "estimated_usd": cost,
        "cost_known": cost_known,
        "prices_supplied": {"input_per_million": price_in, "output_per_million": price_out},
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Estimate grid cost from explicit inputs.")
    parser.add_argument("--runs", type=int, required=True)
    parser.add_argument("--calls-per-run", type=int, default=1)
    parser.add_argument("--prompt-tokens", type=int, required=True)
    parser.add_argument("--completion-tokens", type=int, required=True)
    parser.add_argument("--price-in", type=float, default=None, help="USD per million input tokens")
    parser.add_argument("--price-out", type=float, default=None, help="USD per million output tokens")
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        result = estimate(
            args.runs,
            args.calls_per_run,
            args.prompt_tokens,
            args.completion_tokens,
            args.price_in,
            args.price_out,
        )
    except ValueError as exc:
        print(f"estimate_budget failed: {exc}")
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
