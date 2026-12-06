#!/usr/bin/env python3
"""Probe the judge: 3 batches of 10 threats vs all 38 vectors, max_tokens=16000.

Tries deepseek-v4-flash then glm-5.2 (never equal to the generator gemma-4-31b-it).
Picks the first model with empty_response_rate=0 and 100% parse OK.
Writes results/validity/probe_<model>.json for each model tried.
Exit 0 if a model passes, 4 (INVALID) if none pass.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from experiments.common import file_hash, git_sha, load_config, load_ground_truth, save_json
from src.evaluation import validity as V
from src.evaluation.judge import BatchJudge
from src.models.llm_client import ADAPTION_ENV_KEY, BudgetGuard, LLMClient, MissingCredentialError
from src.models.prices import load_price_table, require_price

APPROVED_PATH = _ROOT / ".bus" / "APPROVED.md"
GENERATOR_MODEL = "gemma-4-31b-it"
CANDIDATE_MODELS = ["deepseek-v4-flash", "glm-5.2"]
BATCH_SIZE = 10
N_BATCHES = 3


def read_approved(path):
    import re
    p = Path(path)
    if not p.is_file():
        return None
    m = re.search(r"^\s*APPROVED\s+([0-9]+(?:\.[0-9]+)?)\s*$", p.read_text(encoding="utf-8"), re.MULTILINE | re.IGNORECASE)
    return float(m.group(1)) if m else None


def main() -> int:
    if not os.environ.get(ADAPTION_ENV_KEY):
        print("probe refused: ADAPTION_API_KEY not set")
        return 2
    cap_usd = read_approved(APPROVED_PATH)
    if cap_usd is None:
        print("probe refused: no approved cap")
        return 2
    cap_tokens = int(os.environ["BUDGET_TOKENS"]) if os.environ.get("BUDGET_TOKENS") else None

    table = load_price_table(str(_ROOT / "configs" / "prices.yaml"))
    config = load_config(str(_ROOT / "configs" / "experiment.yaml"))
    grounds = load_ground_truth(str(_ROOT / "data" / "rand_vectors" / "rand_38.json"))
    truth = V.in_scope_vectors(grounds)

    # 30 threats: cycle through NULL_THREATS
    nulls = list(V.NULL_THREATS)
    threats_pool = (nulls * ((BATCH_SIZE * N_BATCHES) // len(nulls) + 1))[: BATCH_SIZE * N_BATCHES]
    batches = [threats_pool[i * BATCH_SIZE : (i + 1) * BATCH_SIZE] for i in range(N_BATCHES)]

    base_url = "https://api.prod.adaptionlabs.ai/api/v1"
    chosen = None
    results_by_model = {}

    for model in CANDIDATE_MODELS:
        if model == GENERATOR_MODEL:
            print(f"skip {model}: equals generator")
            continue
        judge_price = require_price(table, model)
        total = BudgetGuard(max_usd=cap_usd, max_tokens=cap_tokens, cost_known=True)
        judge_budget = BudgetGuard(parent=total, max_usd=cap_usd, max_tokens=cap_tokens,
                                  price_input_per_million=judge_price["input_per_million"],
                                  price_output_per_million=judge_price["output_per_million"])
        judge_client = LLMClient(provider="adaption", model=model, base_url=base_url,
                                 cache_dir=_ROOT / "cache" / "validity" / "probe" / "judge",
                                 budget=judge_budget, prices=judge_price)
        judge = BatchJudge(judge_client, judge_model=model, generator_model=GENERATOR_MODEL,
                           cache_dir=_ROOT / "cache" / "validity" / "probe" / "verdicts",
                           prompt_name="judge_v1", max_tokens=16000)

        empty_total = 0
        parse_total = 0
        calls_total = 0
        batch_details = []
        for bi, batch in enumerate(batches):
            judge.reset_counters()
            before_empty = judge.empty_responses
            verdicts = judge(batch, truth)
            empty_total += judge.empty_responses
            parse_total += judge.parse_failures
            calls_total += judge.calls
            batch_details.append({
                "batch": bi,
                "n_candidates": len(batch),
                "n_verdicts": len(verdicts),
                "empty_responses": judge.empty_responses,
                "parse_failures": judge.parse_failures,
                "calls": judge.calls,
                "cache_hits": judge.cache_hits,
                "last_error": judge.last_error,
            })
            print(f"  {model} batch {bi}: verdicts={len(verdicts)} empty={judge.empty_responses} parse_fail={judge.parse_failures} calls={judge.calls}")

        total_calls = empty_total + parse_total + calls_total
        empty_rate = (empty_total / total_calls) if total_calls else 0.0
        parse_ok_rate = (calls_total / total_calls) if total_calls else 0.0
        passed = empty_rate == 0.0 and parse_ok_rate == 1.0

        record = {
            "model": model,
            "generator_model": GENERATOR_MODEL,
            "max_tokens": 16000,
            "n_batches": N_BATCHES,
            "batch_size": BATCH_SIZE,
            "n_truth": len(truth),
            "empty_responses": empty_total,
            "parse_failures": parse_total,
            "calls": calls_total,
            "empty_response_rate": empty_rate,
            "parse_ok_rate": parse_ok_rate,
            "passed": passed,
            "batches": batch_details,
            "git_sha": git_sha(),
            "prices_verified_on": table.get("verified_on"),
        }
        out_dir = _ROOT / "results" / "validity"
        out_dir.mkdir(parents=True, exist_ok=True)
        save_json(out_dir / f"probe_{model}.json", record)
        results_by_model[model] = record

        if passed and chosen is None:
            chosen = model
            print(f"  -> {model} PASSES (empty_rate=0, parse_ok=100%)")
        else:
            print(f"  -> {model} {'FAILS' if not passed else 'skipped (already chosen)'}")

    print("\n=== PROBE SUMMARY ===")
    for m, r in results_by_model.items():
        print(f"  {m}: empty_rate={r['empty_response_rate']:.3f} parse_ok={r['parse_ok_rate']:.3f} passed={r['passed']}")
    print(f"CHOSEN: {chosen}")

    if chosen is None:
        print("NO MODEL PASSED: STOP")
        return 4
    # write chosen to a file for downstream steps
    (_ROOT / ".bus" / "CHOSEN_JUDGE.txt").write_text(chosen + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())