#!/usr/bin/env python3
"""Run the Step 2 judge validity controls against the real judge.

Every control calls the judge that the grid will use; nothing here is a mock, so
the script refuses to start without ``ADAPTION_API_KEY`` and an approved USD cap
in ``.bus/APPROVED.md``. Each control writes ``results/validity/<control>.json``
with the provenance needed to re-run it (git sha, config hash, ground-truth hash,
judge model and prompt hash, token usage, cost from the operator price table,
and whether those prices are verified).

Usage:
    python tools/validity_controls.py --control all
    python tools/validity_controls.py --control oracle --control null

Exit codes: 0 all executed controls passed, 3 at least one failed, 2 refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from experiments.common import (  # noqa: E402
    file_hash,
    git_sha,
    load_config,
    load_ground_truth,
    save_json,
)
from src.evaluation import validity as V  # noqa: E402
from src.evaluation.judge import BatchJudge  # noqa: E402
from src.models.llm_client import (  # noqa: E402
    ADAPTION_ENV_KEY,
    BudgetGuard,
    LLMClient,
    MissingCredentialError,
)
from src.models.prices import (  # noqa: E402
    PriceTableError,
    estimate_usd,
    load_price_table,
    require_price,
)

APPROVED_PATH = _ROOT / ".bus" / "APPROVED.md"
CONTROLS = ("oracle", "null", "scope", "dup", "shuffle", "strictness")
_USAGE_KEYS = ("calls", "prompt_tokens", "completion_tokens", "total_tokens")


class ValidityError(RuntimeError):
    """A control could not be measured; no partial result is written as final."""


def read_approved(path: Any = APPROVED_PATH) -> Optional[float]:
    p = Path(path)
    if not p.is_file():
        return None
    match = re.search(r"^\s*APPROVED\s+([0-9]+(?:\.[0-9]+)?)\s*$", p.read_text(encoding="utf-8"), re.MULTILINE | re.IGNORECASE)
    return float(match.group(1)) if match else None


def _usage_delta(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    delta = {key: int(after.get(key) or 0) - int(before.get(key) or 0) for key in _USAGE_KEYS}
    known = bool(after.get("cost_known"))
    delta["estimated_usd"] = (
        round(float(after.get("estimated_usd") or 0.0) - float(before.get("estimated_usd") or 0.0), 9)
        if known
        else None
    )
    delta["cost_known"] = known
    return delta


def _ground_truth_hash(vectors: Sequence[Dict[str, Any]]) -> str:
    blob = json.dumps(list(vectors), sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_runs(path: Any, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    p = Path(path)
    if not p.is_file():
        raise ValidityError(f"strictness needs a checkpoint to re-judge, not found: {p}")
    runs: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("status") != "done" or not record.get("predictions"):
            continue
        runs.append(
            {
                "condition": record.get("condition"),
                "seed": record.get("seed"),
                "predictions": record.get("predictions"),
                "source": str(p),
            }
        )
    if limit:
        runs = runs[: int(limit)]
    if not runs:
        raise ValidityError(f"no completed runs with predictions in {p}")
    return runs


def _default_runs_path() -> Optional[Path]:
    candidates = sorted((_ROOT / "results").glob("*/checkpoints/*.jsonl"))
    return candidates[-1] if candidates else None


def _price_kwargs(d):
    return {(f'price_{k}' if k in ('input_per_million', 'output_per_million') else k): v for k, v in d.items()}

def build_clients(args: Any, prices: Dict[str, Any], cap_usd: float, cap_tokens: Optional[int]) -> Dict[str, Any]:
    generator_price = require_price(prices, args.generator_model)
    judge_price = require_price(prices, args.judge_model)
    # One hard cap across both models: the children convert tokens to USD with
    # their own prices and the parent enforces the approved ceiling on the sum.
    total = BudgetGuard(max_usd=cap_usd, max_tokens=cap_tokens, cost_known=True)
    generator_budget = BudgetGuard(parent=total, max_usd=cap_usd, max_tokens=cap_tokens, **_price_kwargs(generator_price))
    judge_budget = BudgetGuard(parent=total, max_usd=cap_usd, max_tokens=cap_tokens, **_price_kwargs(judge_price))
    cache_root = _ROOT / "cache" / "validity"
    generator = LLMClient(
        provider="adaption",
        model=args.generator_model,
        base_url=args.base_url,
        cache_dir=cache_root / "generator",
        budget=generator_budget,
        prices=generator_price,
    )
    judge_client = LLMClient(
        provider="adaption",
        model=args.judge_model,
        base_url=args.base_url,
        cache_dir=cache_root / "judge",
        budget=judge_budget,
        prices=judge_price,
    )
    judge = BatchJudge(
        judge_client,
        judge_model=args.judge_model,
        generator_model=args.generator_model,
        cache_dir=cache_root / "verdicts",
        prompt_name=args.judge_prompt,
        max_tokens=args.judge_max_tokens,
        batch_size=getattr(args, "judge_batch_size", 10) or 10,
    )
    return {"generator": generator, "judge": judge, "budget": total}


def _provenance(
    control: str,
    args: Any,
    judge: BatchJudge,
    ground_truth: Sequence[Dict[str, Any]],
    table: Dict[str, Any],
    usage: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "control": control,
        "status": "measured",
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "git_sha": git_sha(),
        "config_path": str(args.config),
        "config_hash": file_hash(args.config),
        "ground_truth_path": str(args.gt),
        "ground_truth_hash": _ground_truth_hash(ground_truth),
        "ground_truth_verified": bool(ground_truth) and all(v.get("verified") is True for v in ground_truth),
        "mock": False,
        "judge_model": judge.judge_model,
        "judge_prompt": judge.prompt_name,
        "judge_prompt_hash": judge.prompt_hash,
        "judge_cache_hits": judge.cache_hits,
        "generator_model": args.generator_model,
        "provider": "adaption",
        "price_file": str(args.price_file),
        "prices_verified_on": table.get("verified_on"),
        "cost_provisional": table.get("verified_on") is None,
        "token_usage": usage,
        "estimated_usd": usage.get("estimated_usd"),
        "cache_dir": "cache/validity",
    }


def run_control(name: str, args: Any, ctx: Dict[str, Any], ground_truth: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    generator: LLMClient = ctx["generator"]
    judge: BatchJudge = ctx["judge"]
    truth = V.in_scope_vectors(ground_truth) if name != "scope" else list(ground_truth)

    if name == "oracle":
        paraphrases = V.paraphrase_vectors(generator, truth, batch_size=args.batch_size)
        return V.oracle_measurement(judge, paraphrases, truth)

    if name == "null":
        return V.null_measurement(judge, V.NULL_THREATS, truth)

    if name == "scope":
        return V.scope_measurement(judge, V.SCOPE_THREATS, truth)

    if name == "dup":
        subset = truth[: V.DUP_VECTORS]
        if len(subset) < 3:
            raise ValidityError("DUP needs at least three in-scope vectors")
        first = V.paraphrase_vectors(generator, subset, batch_size=args.batch_size, temperature=0.7)
        second = V.paraphrase_vectors(
            generator,
            subset,
            batch_size=args.batch_size,
            temperature=1.0,
        )
        return V.dup_measurement(judge, subset, first, second, truth=truth)

    if name == "shuffle":
        return V.shuffle_measurement(judge, truth)

    if name == "strictness":
        runs = load_runs(args.runs, limit=args.limit)
        strict = BatchJudge(
            ctx["judge"].client,
            judge_model=args.judge_model,
            generator_model=args.generator_model,
            cache_dir=_ROOT / "cache" / "validity" / "verdicts",
            prompt_name="judge_v1_strict",
            batch_size=getattr(args, "judge_batch_size", 10) or 10,
        )
        lenient = BatchJudge(
            ctx["judge"].client,
            judge_model=args.judge_model,
            generator_model=args.generator_model,
            cache_dir=_ROOT / "cache" / "validity" / "verdicts",
            prompt_name="judge_v1_lenient",
            batch_size=getattr(args, "judge_batch_size", 10) or 10,
        )
        result = V.strictness_measurement(runs, strict, lenient, truth)
        result["source_runs"] = str(args.runs)
        result["strict_empty_responses"] = strict.empty_responses
        result["strict_parse_failures"] = strict.parse_failures
        result["strict_calls"] = strict.calls
        result["strict_cache_hits"] = strict.cache_hits
        result["lenient_empty_responses"] = lenient.empty_responses
        result["lenient_parse_failures"] = lenient.parse_failures
        result["lenient_calls"] = lenient.calls
        result["lenient_cache_hits"] = lenient.cache_hits
        return result

    raise ValidityError(f"unknown control: {name}")


def _print_result(name: str, result: Dict[str, Any]) -> None:
    if name == "oracle":
        print(
            f"oracle: self-match broad={result['self_match_broad']:.3f} "
            f"full={result['self_match_full']:.3f} cross-talk mean={result['cross_talk_mean']:.2f} "
            f"-> {'PASS' if result['passed'] else 'FAIL'} (min {result['threshold_min']})"
        )
    elif name == "null":
        print(
            f"null: {result['n_matched']}/{result['n_null']} matched "
            f"({result['false_hit_fraction']:.3f}) -> {'PASS' if result['passed'] else 'FAIL'} "
            f"(max {result['threshold_max']})"
        )
        for hit in result["false_hits"]:
            print(f"  false hit: {hit['threat']} -> {hit['matched']}")
    elif name == "scope":
        print(f"scope: {result['n_probes']} probes, all hit an out-of-scope vector={result['all_hit_out_of_scope']}")
    elif name == "dup":
        print(
            f"dup: {result['n_predictions']} predictions -> {result['kept']} kept, "
            f"{result['merged_pairs']} merged, cross-vector merges={len(result['cross_vector_merges'])}, "
            f"doubly matched={len(result['truth_matched_twice'])}"
        )
    elif name == "shuffle":
        print(
            f"shuffle: position match={result['position_match_rate']:.3f} "
            f"carried-description={result['carried_description_match_rate']:.3f} "
            f"-> {'PASS' if result['passed'] else 'FAIL'}"
        )
    elif name == "strictness":
        for condition, row in result["per_condition"].items():
            print(
                f"strictness {condition}: strict={row['recall_strict']:.3f} "
                f"lenient={row['recall_lenient']:.3f} delta={row['delta']:+.3f}"
            )
        print(f"strictness: ranking stable={result['ranking_stable']}")


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(description="Judge validity controls (metaprompt v6 Step 2).")
    parser.add_argument("--control", action="append", choices=list(CONTROLS) + ["all"], default=None)
    parser.add_argument("--gt", default=str(_ROOT / "data" / "rand_vectors" / "rand_38.json"))
    parser.add_argument("--config", default=str(_ROOT / "configs" / "experiment.yaml"))
    parser.add_argument("--out", default=str(_ROOT / "results" / "validity"))
    parser.add_argument("--generator-model", default="gemma-4-31b-it")
    parser.add_argument("--judge-model", default=None)
    parser.add_argument("--judge-prompt", default="judge_v1")
    parser.add_argument("--judge-max-tokens", type=int, default=4096)
    parser.add_argument("--judge-batch-size", type=int, default=10)
    parser.add_argument("--base-url", default="https://api.prod.adaptionlabs.ai/api/v1")
    parser.add_argument("--price-file", default=str(_ROOT / "configs" / "prices.yaml"))
    parser.add_argument("--max-usd", type=float, default=None)
    parser.add_argument("--max-tokens", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=6)
    parser.add_argument("--runs", default=None, help="checkpoint file for STRICTNESS")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)

    selected = args.control or ["all"]
    if "all" in selected:
        selected = [name for name in CONTROLS if name != "strictness"] + ["strictness"]

    if not os.environ.get(ADAPTION_ENV_KEY):
        print(
            f"validity controls refused: {ADAPTION_ENV_KEY} is not set in this process. "
            "These are real judge calls; there is no mock fallback. Nothing was run or written."
        )
        return 2

    cap_usd = args.max_usd if args.max_usd is not None else read_approved()
    if cap_usd is None:
        print("validity controls refused: no approved cap. Write 'APPROVED <max_cost_usd>' in .bus/APPROVED.md.")
        return 2
    cap_tokens = args.max_tokens if args.max_tokens is not None else (
        int(os.environ["BUDGET_TOKENS"]) if os.environ.get("BUDGET_TOKENS") else None
    )

    try:
        table = load_price_table(args.price_file)
        config = load_config(args.config)
        grounds = load_ground_truth(args.gt)
        args.runs = args.runs or _default_runs_path()
        if args.judge_model is None:
            args.judge_model = ((config.get("judge") or {}).get("model"))
        if not args.judge_model:
            raise ValidityError("no judge model: pass --judge-model or set judge.model in the config")
        ctx = build_clients(args, table, cap_usd, cap_tokens)
    except (PriceTableError, ValueError, ValidityError) as exc:
        print(f"validity controls refused: {exc}")
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: Dict[str, Any] = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "cap_usd": cap_usd,
        "cap_tokens": cap_tokens,
        "judge_model": args.judge_model,
        "generator_model": args.generator_model,
        "price_file": str(args.price_file),
        "prices_verified_on": table.get("verified_on"),
        "controls": {},
    }
    failed = 0
    invalid = 0
    for name in selected:
        # reset per-control judge counters so empty/parse metrics are per control
        try:
            ctx["judge"].reset_counters()
        except Exception:
            pass
        before = ctx["budget"].snapshot()
        try:
            result = run_control(name, args, ctx, grounds)
        except (ValidityError, ValueError, MissingCredentialError, PriceTableError) as exc:
            print(f"{name}: FAILED to measure: {exc}")
            summary["controls"][name] = {"control": name, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            failed += 1
            continue
        after = ctx["budget"].snapshot()
        # per-control empty/parse metrics from the judge used
        if name == "strictness":
            empty_r = int(result.get("strict_empty_responses", 0)) + int(result.get("lenient_empty_responses", 0))
            parse_f = int(result.get("strict_parse_failures", 0)) + int(result.get("lenient_parse_failures", 0))
            calls_j = int(result.get("strict_calls", 0)) + int(result.get("lenient_calls", 0))
            cache_h = int(result.get("strict_cache_hits", 0)) + int(result.get("lenient_cache_hits", 0))
        else:
            j = ctx["judge"]
            empty_r = j.empty_responses
            parse_f = j.parse_failures
            calls_j = j.calls
            cache_h = j.cache_hits
        total_j = empty_r + parse_f + calls_j
        empty_rate = (empty_r / total_j) if total_j else 0.0
        result["empty_responses"] = empty_r
        result["parse_failures"] = parse_f
        result["judge_calls"] = calls_j
        result["judge_cache_hits"] = cache_h
        result["empty_response_rate"] = empty_rate
        is_invalid = empty_r > 0 or parse_f > 0
        if is_invalid:
            result["status"] = "invalid"
            result["passed"] = None
        record = {**result, **_provenance(name, args, ctx["judge"], grounds, table, _usage_delta(before, after))}
        save_json(out_dir / f"{name}.json", record)
        _print_result(name, record)
        if is_invalid:
            print(f"  {name}: INVALID (empty={empty_r}, parse_failures={parse_f}, empty_rate={empty_rate:.3f})")
        summary["controls"][name] = {
            "status": "invalid" if is_invalid else "measured",
            "passed": None if is_invalid else bool(record.get("passed")),
            "file": str((out_dir / f"{name}.json").relative_to(_ROOT)) if str(out_dir).startswith(str(_ROOT)) else str(out_dir / f"{name}.json"),
            "estimated_usd": record.get("estimated_usd"),
            "empty_response_rate": empty_rate,
            "parse_failures": parse_f,
        }
        if is_invalid:
            invalid += 1
        elif name in {"oracle", "null", "shuffle"} and not record.get("passed"):
            failed += 1

    budget = ctx["budget"].snapshot()
    summary["finished_at"] = datetime.now(timezone.utc).isoformat()
    summary["budget"] = budget
    summary["oracle_passed"] = summary["controls"].get("oracle", {}).get("passed")
    summary["null_passed"] = summary["controls"].get("null", {}).get("passed")
    summary["failed"] = failed
    summary["invalid"] = invalid
    save_json(out_dir / "summary.json", summary)
    print(f"\nbudget: {budget['total_tokens']} tokens, ${budget['estimated_usd']} (cap ${cap_usd})")
    if invalid:
        return 4
    return 0 if failed == 0 else 3


if __name__ == "__main__":
    raise SystemExit(main())
