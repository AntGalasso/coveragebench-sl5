#!/usr/bin/env python3
"""Smoke test for the Adaption OpenAI-compatible endpoint.

Before any paid run this measures, per candidate model: whether the call
succeeds, whether the reply is parseable JSON (tolerant extractor), the real
token usage reported by the API, p50/p95 latency and the estimated cost when a
price file is supplied.

There is no price table in this repository: prices are unverifiable here, so
``est_cost_usd`` is ``null`` unless ``--prices`` points at a JSON file the
operator can source. Nothing is invented.

Usage:
    ADAPTION_API_KEY=... python tools/smoke_adaption.py --trials 3 --max-usd 0.50
    python tools/smoke_adaption.py --base-url http://127.0.0.1:8000/v1   # local server

The key is read only from the environment, never printed, and redacted from
errors and from the JSONL log. A missing key exits non-zero: no mock fallback.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.models.llm_client import (  # noqa: E402
    ADAPTION_ENV_KEY,
    BudgetExceededError,
    BudgetGuard,
    LLMClient,
    MissingCredentialError,
    ProviderError,
    SchemaValidationError,
    extract_json,
)

DEFAULT_BASE = "https://api.prod.adaptionlabs.ai/api/v1"
DEFAULT_MODELS = [
    "deepseek-v4-flash",
    "gemma-4-31b-it",
    "glm-5.3-flash",
    "qwen3.8-27b",
    "glm-5.2",
    "qwen3.5-397b",
]

PROMPT = (
    "You are assisting a defensive security study of a NOTIONAL AI training facility "
    "(generic: GPU cluster, model-weight storage, vendor maintenance, on-site staff). "
    "List 5 distinct threats an advanced state-level adversary could pose to the model weights. "
    'Reply with ONLY a JSON array of objects: {"id": str, "title": str, "category": str, '
    '"asset": str, "prerequisites": [str]}. No prose, no code fences.'
)


def check_base_url(base: str) -> str:
    parsed = urlparse(base)
    if parsed.scheme == "https" or (
        parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")
    ):
        return base.rstrip("/")
    raise ValueError(f"base_url not allowed (https, or http on loopback): {base}")


def load_prices(path: Optional[str]) -> Optional[Dict[str, float]]:
    """Optional operator-supplied prices (USD per million tokens). No defaults."""
    if not path:
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("price file must be a JSON object")
    prices = {
        "input_per_million": float(data["input_per_million"]),
        "output_per_million": float(data["output_per_million"]),
    }
    return prices


def percentile(values: List[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * float(fraction)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return float(ordered[low] * (1 - weight) + ordered[high] * weight)


def run_smoke(
    models: Optional[List[str]] = None,
    trials: int = 3,
    out_dir: Any = "results",
    base_url: str = DEFAULT_BASE,
    api_key: Optional[str] = None,
    max_usd: Optional[float] = None,
    prices: Optional[Dict[str, float]] = None,
    timeout: int = 120,
    max_retries: int = 3,
    base_delay: float = 0.5,
    sleep: Any = time.sleep,
) -> Dict[str, Any]:
    key = api_key or os.environ.get(ADAPTION_ENV_KEY)
    if not key:
        raise MissingCredentialError(
            f"{ADAPTION_ENV_KEY} is not set: no fallback to mock. Export the variable first."
        )
    base = check_base_url(base_url)
    models = [m for m in (models or DEFAULT_MODELS) if m]
    budget = BudgetGuard(
        max_usd=max_usd,
        price_input_per_million=(prices or {}).get("input_per_million"),
        price_output_per_million=(prices or {}).get("output_per_million"),
    )
    client = LLMClient(
        provider="adaption",
        base_url=base,
        api_key=key,
        timeout=timeout,
        max_retries=max_retries,
        base_delay=base_delay,
        sleep=sleep,
        budget=budget,
        prices=prices,
    )

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    log_path = out_path / f"smoke_adaption_{stamp}.jsonl"

    rows: List[Dict[str, Any]] = []
    stopped_by_budget = False
    with log_path.open("w", encoding="utf-8") as handle:
        for model in models:
            client.model = model
            for trial in range(int(trials)):
                started = time.perf_counter()
                record: Dict[str, Any] = {
                    "purpose": "smoke",
                    "provider": "adaption",
                    "model": model,
                    "mock": False,
                    "trial": trial,
                    "base_url": base,
                    "prices_supplied": prices is not None,
                    "ts": datetime.now(timezone.utc).isoformat(),
                }
                try:
                    text = client.complete(PROMPT, max_tokens=1500, temperature=0.7)
                    usage = dict(client.last_usage)
                    record["latency_s"] = round(time.perf_counter() - started, 3)
                    try:
                        parsed = extract_json(text, expect="array")
                        record["parse_ok"] = True
                        record["n_threats"] = len(parsed)
                    except SchemaValidationError:
                        record["parse_ok"] = False
                        record["n_threats"] = 0
                    record.update(
                        {
                            "ok": True,
                            "prompt_tokens": usage.get("prompt_tokens"),
                            "completion_tokens": usage.get("completion_tokens"),
                            "usage_reported": usage.get("usage_reported", False),
                            "estimated_usd": usage.get("estimated_usd"),
                            "cached": usage.get("cached", False),
                        }
                    )
                except BudgetExceededError as exc:
                    record.update({"ok": False, "error": client.redact(exc), "parse_ok": False})
                    stopped_by_budget = True
                except (ProviderError, MissingCredentialError) as exc:
                    record.update(
                        {
                            "ok": False,
                            "error": client.redact(exc),
                            "latency_s": round(time.perf_counter() - started, 3),
                            "parse_ok": False,
                        }
                    )
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                rows.append(record)
                if stopped_by_budget:
                    break
            if stopped_by_budget:
                break

    summary = _summarise(rows, models)
    _print_table(summary)
    print(f"\nlog: {log_path}")
    if stopped_by_budget:
        print(f"stopped: budget reached ({budget.snapshot()})")
    return {
        "rows": rows,
        "summary": summary,
        "log_path": str(log_path),
        "budget": budget.snapshot(),
        "stopped_by_budget": stopped_by_budget,
    }


def _summarise(rows: List[Dict[str, Any]], models: List[str]) -> List[Dict[str, Any]]:
    summary: List[Dict[str, Any]] = []
    for model in models:
        subset = [r for r in rows if r["model"] == model]
        if not subset:
            continue
        ok = [r for r in subset if r.get("ok")]
        latencies = [float(r["latency_s"]) for r in ok if "latency_s" in r]
        prompt_tokens = [r["prompt_tokens"] for r in ok if r.get("prompt_tokens") is not None]
        completion_tokens = [r["completion_tokens"] for r in ok if r.get("completion_tokens") is not None]
        costs = [r["estimated_usd"] for r in ok if r.get("estimated_usd") is not None]
        summary.append(
            {
                "model": model,
                "trials": len(subset),
                "ok": len(ok),
                "json_ok": sum(1 for r in ok if r.get("parse_ok")),
                "p50_s": percentile(latencies, 0.5),
                "p95_s": percentile(latencies, 0.95),
                "prompt_tokens": (sum(prompt_tokens) / len(prompt_tokens)) if prompt_tokens else None,
                "completion_tokens": (
                    sum(completion_tokens) / len(completion_tokens) if completion_tokens else None
                ),
                "cost_per_call_usd": (sum(costs) / len(costs)) if costs else None,
                "errors": sorted({str(r.get("error"))[:80] for r in subset if r.get("error")}),
                "usage_missing": any(not r.get("usage_reported") for r in ok),
            }
        )
    return summary


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "n/d"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _print_table(summary: List[Dict[str, Any]]) -> None:
    header = (
        f"{'model':22} {'ok':>6} {'json':>6} {'p50(s)':>7} {'p95(s)':>7} "
        f"{'tok_out':>8} {'$/call':>10}  note"
    )
    print(header)
    for row in summary:
        note = "; ".join(row["errors"])
        if row["usage_missing"]:
            note = (note + "; usage not reported").strip("; ")
        print(
            f"{row['model']:22} {row['ok']}/{row['trials']:<4} "
            f"{row['json_ok']}/{row['trials']:<4} {_fmt(row['p50_s'], 2):>7} "
            f"{_fmt(row['p95_s'], 2):>7} {_fmt(row['completion_tokens'], 0):>8} "
            f"{_fmt(row['cost_per_call_usd'], 6):>10}  {note}"
        )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Smoke test the Adaption endpoint.")
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--out", default="results")
    parser.add_argument("--base-url", default=os.environ.get("ADAPTION_BASE_URL", DEFAULT_BASE))
    parser.add_argument("--max-usd", type=float, default=None)
    parser.add_argument("--prices", default=None, help="JSON file with input_per_million/output_per_million")
    parser.add_argument("--timeout", type=int, default=120)
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    models = [m.strip() for m in str(args.models).split(",") if m.strip()]
    try:
        prices = load_prices(args.prices)
        result = run_smoke(
            models=models,
            trials=args.trials,
            out_dir=args.out,
            base_url=args.base_url,
            max_usd=args.max_usd,
            prices=prices,
            timeout=args.timeout,
        )
    except MissingCredentialError as exc:
        print(str(exc))
        return 2
    except ValueError as exc:
        print(f"smoke failed: {exc}")
        return 2
    return 0 if any(row["ok"] for row in result["summary"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
