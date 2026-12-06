#!/usr/bin/env python3
"""Estimate a grid's token and USD cost.

Two modes:

1. **Calibrated** from a checkpoint (``--from-checkpoint``): real token usage
   already logged for finished runs, projected onto the pre-registered matrix,
   plus one judge call per run. Per-condition projection is only attempted when
   the checkpoint recorded per-run usage; a shared budget guard writes
   grid-cumulative snapshots, and the script detects that instead of pretending
   the deltas are per-run measurements.
2. **Explicit** (``--runs --calls-per-run --prompt-tokens --completion-tokens``):
   the original arithmetic on operator-supplied numbers.

Prices always come from a price file (``--price-file``). A model missing from
it has no cost: ``cost_known: false`` rather than a guess (PREREG §5).

    python scripts/estimate_budget.py --from-checkpoint results/mve_run002/checkpoints/76908d4b45b9e90e.jsonl \
        --price-file configs/prices.yaml --generator-model gemma-4-31b-it --judge-model deepseek-v4-flash \
        --budget-usd 5 --budget-tokens 4000000

Exit codes: 0 estimate inside the caps, 3 over a cap, 2 bad input.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

PREREG_CONDITIONS = ("C0", "C4", "C6")
PER_RUN_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")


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


# --------------------------------------------------------------------------- #
# Calibration from an existing checkpoint


def _total_tokens(record: Dict[str, Any]) -> Optional[int]:
    usage = record.get("token_usage") or {}
    value = usage.get("total_tokens")
    if value is None and usage.get("prompt_tokens") is not None:
        value = int(usage.get("prompt_tokens") or 0) + int(usage.get("completion_tokens") or 0)
    return None if value is None else int(value)


def calibrate_from_checkpoint(path: Any, usage: str = "auto") -> Dict[str, Any]:
    """Read real usage of finished runs and say whether it is per-run.

    ``usage`` is ``auto`` (a monotone token series is treated as a shared,
    cumulative budget-guard snapshot), ``per-run`` or ``cumulative``. The
    heuristic is stated in the output instead of being silently trusted.
    """
    if usage not in {"auto", "per-run", "cumulative"}:
        raise ValueError(f"usage must be auto, per-run or cumulative: {usage!r}")
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"checkpoint not found: {p}")
    records: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("status") == "done":
            records.append(record)
    if not records:
        raise ValueError(f"no completed runs in {p}")

    totals = [_total_tokens(r) for r in records]
    known = [(r, t) for r, t in zip(records, totals) if t is not None]
    if not known:
        raise ValueError(f"no token usage recorded in {p}: cannot calibrate")
    ordered = [t for _r, t in known]
    monotone = all(a <= b for a, b in zip(ordered, ordered[1:])) and len(set(ordered)) > 1
    # A shared budget guard makes every snapshot cumulative, so the last one is
    # the grid total and the earlier ones are not per-run numbers.
    cumulative = usage == "cumulative" or (usage == "auto" and monotone)
    detection = "declared" if usage != "auto" else ("monotone-series" if monotone else "non-monotone-series")
    total_tokens = ordered[-1] if cumulative else sum(ordered)
    calls = None
    if cumulative:
        calls = int(((known[-1][0].get("token_usage") or {}).get("calls")) or 0) or None
    else:
        calls = sum(int(((r.get("token_usage") or {}).get("calls")) or 0) for r, _t in known)

    by_condition: Dict[str, Dict[str, Any]] = {}
    for record, tokens in known:
        condition = str(record.get("condition"))
        entry = by_condition.setdefault(condition, {"runs": 0, "tokens": 0})
        entry["runs"] += 1
        entry["tokens"] += tokens

    per_condition = None
    if not cumulative:
        per_condition = {
            condition: {
                "runs": entry["runs"],
                "tokens_total": entry["tokens"],
                "tokens_per_run": entry["tokens"] / entry["runs"],
            }
            for condition, entry in sorted(by_condition.items())
        }

    return {
        "checkpoint": str(p),
        "runs": len(records),
        "runs_with_usage": len(known),
        "calls": calls,
        "total_tokens": total_tokens,
        "tokens_per_run": total_tokens / len(known),
        "per_record_usage_is_cumulative": cumulative,
        "usage_detection": detection,
        "per_condition": per_condition,
        "conditions_in_checkpoint": sorted(by_condition),
        "models": sorted({str(r.get("model")) for r in records if r.get("model")}),
        "note": (
            "the checkpoint records a shared budget-guard snapshot, so per-record token "
            "counts are grid-cumulative and cannot be attributed to a single run or condition; "
            "only the grid total and the per-run average are measured"
            if cumulative
            else "per-record usage is this run's own usage; per-condition projection is measured"
        ),
    }


def judge_prompt_token_estimate(
    ground_truth: List[Dict[str, Any]],
    n_predictions: int,
    prompt_name: str = "judge_v1",
) -> Dict[str, Any]:
    """Heuristic size of one judge call, from the real rendered prompt.

    Characters divided by four is a heuristic, not a measurement: it exists so
    the budget projection is not zero and is labelled ``estimate_basis``.
    """
    from src.core.prompts import load_prompt
    from src.evaluation.judge import BatchJudge
    from src.models.llm_client import LLMClient

    judge = BatchJudge(LLMClient.mock(), prompt_text=load_prompt(prompt_name))
    stand_in = list(ground_truth[: max(1, int(n_predictions))])
    prompt = judge.build_prompt(stand_in, ground_truth)
    chars = len(prompt)
    return {
        "prompt_chars": chars,
        "prompt_tokens": math.ceil(chars / 4),
        "estimate_basis": "characters/4 over the rendered judge prompt",
        "prediction_text_basis": "ground-truth titles used as a length stand-in",
        "judge_prompt": prompt_name,
    }


def estimate_grid(
    calibration: Dict[str, Any],
    *,
    seeds_per_condition: int,
    judge_prompt_tokens: int,
    judge_completion_tokens: int,
    generator_prices: Optional[Dict[str, float]] = None,
    judge_prices: Optional[Dict[str, float]] = None,
    conditions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    conditions = list(conditions or calibration.get("conditions_in_checkpoint") or PREREG_CONDITIONS)
    seeds = max(1, int(seeds_per_condition))
    judge_per_run = int(judge_prompt_tokens) + int(judge_completion_tokens)

    rows: List[Dict[str, Any]] = []
    for condition in conditions:
        measured = (calibration.get("per_condition") or {}).get(condition)
        generator_per_run = (
            measured["tokens_per_run"] if measured else float(calibration["tokens_per_run"])
        )
        runs = seeds
        generator_tokens = generator_per_run * runs
        judge_tokens = judge_per_run * runs
        rows.append(
            {
                "condition": condition,
                "runs": runs,
                "generator_tokens": round(generator_tokens),
                "judge_tokens": judge_tokens,
                "total_tokens": round(generator_tokens) + judge_tokens,
                "generator_tokens_per_run": round(generator_per_run, 1),
                "generator_tokens_measured": bool(measured),
            }
        )

    generator_tokens_total = sum(row["generator_tokens"] for row in rows)
    judge_tokens_total = sum(row["judge_tokens"] for row in rows)
    runs_total = sum(row["runs"] for row in rows)

    def _usd(prompt_tokens: int, completion_tokens: int, prices: Optional[Dict[str, float]]) -> Optional[float]:
        if not prices:
            return None
        return (
            prompt_tokens * float(prices["input_per_million"]) / 1e6
            + completion_tokens * float(prices["output_per_million"]) / 1e6
        )

    # Generator prompt/completion split: keep the measured ratio when we have it.
    generator_ratio = _measured_output_ratio(calibration)
    generator_prompt = round(generator_tokens_total * (1.0 - generator_ratio))
    generator_completion = generator_tokens_total - generator_prompt
    judge_prompt_total = int(judge_prompt_tokens) * runs_total
    judge_completion_total = int(judge_completion_tokens) * runs_total

    generator_usd = _usd(generator_prompt, generator_completion, generator_prices)
    judge_usd = _usd(judge_prompt_total, judge_completion_total, judge_prices)
    total_usd = None if generator_usd is None or judge_usd is None else generator_usd + judge_usd

    return {
        "conditions": conditions,
        "seeds_per_condition": seeds,
        "runs": runs_total,
        "rows": rows,
        "generator_tokens": generator_tokens_total,
        "judge_tokens": judge_tokens_total,
        "total_tokens": generator_tokens_total + judge_tokens_total,
        "generator_prompt_tokens": generator_prompt,
        "generator_completion_tokens": generator_completion,
        "judge_prompt_tokens": judge_prompt_total,
        "judge_completion_tokens": judge_completion_total,
        "generator_usd": generator_usd,
        "judge_usd": judge_usd,
        "estimated_usd": None if total_usd is None else round(total_usd, 6),
        "cost_known": total_usd is not None,
        "calibration": calibration,
    }


def _measured_output_ratio(calibration: Dict[str, Any]) -> float:
    """Completion share of measured generator tokens, or 0.5 when unknown."""
    record = calibration.get("output_ratio")
    if isinstance(record, float) and 0.0 <= record <= 1.0:
        return record
    return 0.5


def check_caps(estimate_result: Dict[str, Any], budget_usd: Optional[float], budget_tokens: Optional[int]) -> Dict[str, Any]:
    tokens = int(estimate_result["total_tokens"])
    usd = estimate_result.get("estimated_usd")
    within_tokens = budget_tokens is None or tokens <= int(budget_tokens)
    within_usd = budget_usd is None or (usd is not None and usd <= float(budget_usd))
    return {
        "budget_usd": budget_usd,
        "budget_tokens": budget_tokens,
        "within_usd": within_usd,
        "within_tokens": within_tokens,
        "within_budget": within_tokens and within_usd,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Estimate grid cost from measurements or explicit inputs.")
    parser.add_argument("--from-checkpoint", default=None, help="checkpoint JSONL of finished runs")
    parser.add_argument("--seeds-per-condition", type=int, default=3)
    parser.add_argument("--judge-prompt-tokens", type=int, default=None)
    parser.add_argument("--judge-completion-tokens", type=int, default=200)
    parser.add_argument("--price-file", default=str(_ROOT / "configs" / "prices.yaml"))
    parser.add_argument("--generator-model", default="gemma-4-31b-it")
    parser.add_argument("--judge-model", default="deepseek-v4-flash")
    parser.add_argument("--gt", default=str(_ROOT / "data" / "rand_vectors" / "rand_38.json"))
    parser.add_argument("--budget-usd", type=float, default=None)
    parser.add_argument("--budget-tokens", type=int, default=None)
    parser.add_argument("--out", default=None)
    # explicit mode
    parser.add_argument("--runs", type=int, default=None)
    parser.add_argument("--calls-per-run", type=int, default=1)
    parser.add_argument("--prompt-tokens", type=int, default=None)
    parser.add_argument("--completion-tokens", type=int, default=None)
    parser.add_argument("--price-in", type=float, default=None, help="USD per million input tokens")
    parser.add_argument("--price-out", type=float, default=None, help="USD per million output tokens")
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.from_checkpoint:
        try:
            from experiments.common import load_ground_truth
            from src.models.prices import PriceTableError, load_price_table, price_for

            calibration = calibrate_from_checkpoint(args.from_checkpoint)
            table = load_price_table(args.price_file)
            generator_prices = price_for(table, args.generator_model)
            judge_prices = price_for(table, args.judge_model)
            ground_truth = load_ground_truth(args.gt)
            n_predictions = 12
            judge_estimate = judge_prompt_token_estimate(ground_truth, n_predictions)
            judge_prompt_tokens = (
                args.judge_prompt_tokens
                if args.judge_prompt_tokens is not None
                else judge_estimate["prompt_tokens"]
            )
            calibration["output_ratio"] = _checkpoint_output_ratio(args.from_checkpoint)
            result = estimate_grid(
                calibration,
                seeds_per_condition=args.seeds_per_condition,
                judge_prompt_tokens=judge_prompt_tokens,
                judge_completion_tokens=args.judge_completion_tokens,
                generator_prices=generator_prices,
                judge_prices=judge_prices,
            )
        except (ValueError, PriceTableError) as exc:
            print(f"estimate_budget failed: {exc}")
            return 2
        result["prices"] = {
            "file": str(args.price_file),
            "verified_on": table.get("verified_on"),
            "provisional": table.get("verified_on") is None,
            "generator_model": args.generator_model,
            "judge_model": args.judge_model,
        }
        result["judge_call"] = {
            **judge_estimate,
            "prompt_tokens_used": judge_prompt_tokens,
            "completion_tokens_used": args.judge_completion_tokens,
        }
        result["mode"] = "calibrated"
    else:
        if args.runs is None or args.prompt_tokens is None or args.completion_tokens is None:
            print(
                "estimate_budget failed: give --from-checkpoint, or --runs --prompt-tokens --completion-tokens"
            )
            return 2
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
        result["mode"] = "explicit"

    result["caps"] = check_caps(result, args.budget_usd, args.budget_tokens)
    print(json.dumps(result, indent=2))
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"written: {out}")
    if args.budget_usd is None and args.budget_tokens is None:
        return 0
    return 0 if result["caps"]["within_budget"] else 3


def _checkpoint_output_ratio(path: Any) -> Optional[float]:
    """Completion share of the *first* record's usage, when it looks per-run."""
    p = Path(path)
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        usage = record.get("token_usage") or {}
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        if prompt and completion:
            return float(completion) / float(prompt + completion)
    return None


if __name__ == "__main__":
    raise SystemExit(main())
