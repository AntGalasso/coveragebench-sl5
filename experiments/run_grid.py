"""Grid runner: conditions x models x seeds x systems, with checkpoint and resume.

Every job is one ``(condition, model, seed, system)`` tuple executed through
``CONDITION_REGISTRY``. Jobs run in a bounded worker pool, each finished job is
appended atomically to ``results/checkpoints/<grid_id>.jsonl`` and ``--resume``
skips the tuples already in that file, so an interrupted grid never re-pays a
completed call. Every record carries its traceability metadata (git sha, config
hash, prompt hash, schema version, real token usage, cost only when known).

Usage:
    python experiments/run_grid.py --config configs/experiment.yaml --resume
    python experiments/run_grid.py --mock --conditions C0 C6 --seeds 42 --max-workers 2
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from experiments.common import (  # noqa: E402
    DEFAULT_OUTPUT_DIR,
    build_metadata,
    client_usage,
    evaluate,
    file_hash,
    ground_truth_verified,
    load_config,
    load_ground_truth,
    load_system_description,
    save_json,
)
from src.core.prompts import all_prompt_hashes  # noqa: E402
from src.core.pipeline import RunContext  # noqa: E402
from src.core.registry import run_condition, stage_names  # noqa: E402
from src.evaluation.judge import BatchJudge  # noqa: E402
from src.models.llm_client import BudgetGuard, LLMClient  # noqa: E402


def _sorted_unique(values: Sequence[Any]) -> List[str]:
    seen: List[str] = []
    for value in values:
        text = str(value)
        if text not in seen:
            seen.append(text)
    return seen


def resolve_matrix(
    config: Dict[str, Any],
    conditions: Optional[Sequence[str]] = None,
    seeds: Optional[Sequence[int]] = None,
    models: Optional[Sequence[str]] = None,
    systems: Optional[Sequence[str]] = None,
) -> Dict[str, List[str]]:
    return {
        "conditions": _sorted_unique(conditions or config.get("conditions") or ["C0"]),
        "seeds": _sorted_unique(seeds or config.get("seeds") or [config.get("seed", 42)]),
        "models": _sorted_unique(models or config.get("models") or ["mock-default"]),
        "systems": _sorted_unique(systems or config.get("systems") or [config.get("system_description_path")]),
    }


def grid_id(matrix: Dict[str, List[str]], config_path: Any = None) -> str:
    payload = json.dumps(
        {
            "matrix": matrix,
            "config_hash": file_hash(config_path),
            "condition_registry": {
                name: stage_names(name) for name in matrix["conditions"]
            },
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def checkpoint_path(output_dir: Any, grid: str) -> Path:
    return Path(output_dir) / "checkpoints" / f"{grid}.jsonl"


def job_key(condition: str, model: str, seed: str, system: str) -> str:
    return f"{condition}|{model}|{seed}|{system}"


def load_completed(path: Path) -> set:
    done: set = set()
    if not path.is_file():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # a torn last line is ignored; its job simply runs again
        if isinstance(record, dict) and record.get("status") == "done" and record.get("key"):
            done.add(str(record["key"]))
    return done


class Checkpoint:
    """Append-only JSONL; one lock per grid so worker threads cannot interleave."""

    def __init__(self, path: Path, resume: bool) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        mode = "a" if resume and path.is_file() else "w"
        with self.path.open(mode, encoding="utf-8"):
            pass

    def append(self, record: Dict[str, Any]) -> None:
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())


def _model_details(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    detail = config.get("models_detail")
    if not detail:
        try:
            detail = load_config(_ROOT / "configs" / "models.yaml").get("models", [])
        except (OSError, ValueError):
            detail = []
    return [entry for entry in detail if isinstance(entry, dict)]


def _model_entry(config: Dict[str, Any], name: str) -> Dict[str, Any]:
    for entry in _model_details(config):
        if isinstance(entry, dict) and entry.get("name") == name:
            return entry
    return {"name": name, "provider": "mock", "model": "mock", "temperature": 0.0}


def _make_client(
    entry: Dict[str, Any],
    *,
    cache_dir: Any,
    budget: Optional[BudgetGuard],
    prices: Optional[Dict[str, float]],
    api_key: Optional[str],
    mock: bool,
) -> LLMClient:
    provider = "mock" if mock or entry.get("provider") == "mock" else entry.get("provider", "mock")
    return LLMClient(
        provider=provider,
        model=entry.get("model"),
        base_url=entry.get("base_url"),
        api_key=api_key,
        temperature=entry.get("temperature", 0.0),
        cache_dir=None if provider == "mock" else cache_dir,
        budget=budget,
        prices=prices,
    )


def run_grid(
    config_path: Any = None,
    output_dir: Any = None,
    max_workers: int = 4,
    resume: bool = False,
    conditions: Optional[Sequence[str]] = None,
    seeds: Optional[Sequence[int]] = None,
    models: Optional[Sequence[str]] = None,
    systems: Optional[Sequence[str]] = None,
    mock: bool = False,
    max_usd: Optional[float] = None,
    max_tokens: Optional[int] = None,
    prices: Optional[Dict[str, float]] = None,
    judge_client: Any = None,
    judge_model: Optional[str] = None,
    client_factory: Optional[Callable[[Dict[str, Any]], LLMClient]] = None,
) -> Dict[str, Any]:
    config = load_config(config_path)
    matrix = resolve_matrix(config, conditions, seeds, models, systems)
    gid = grid_id(matrix, config_path)
    out_dir = Path(output_dir or config.get("output_dir") or DEFAULT_OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    checkpoint = Checkpoint(checkpoint_path(out_dir, gid), resume=resume)
    completed = load_completed(checkpoint.path) if resume else set()
    cache_dir = out_dir.parent / "cache" / "responses" if out_dir.name == "results" else out_dir / "cache"
    config_path_resolved = config_path or (_ROOT / "configs" / "experiment.yaml")

    ground_truth = load_ground_truth(config.get("ground_truth_path"))
    gt_verified = ground_truth_verified(ground_truth)
    prompt_hashes = all_prompt_hashes()
    budget = BudgetGuard(
        max_usd=max_usd,
        max_tokens=max_tokens,
        price_input_per_million=(prices or {}).get("input_per_million"),
        price_output_per_million=(prices or {}).get("output_per_million"),
    )

    jobs: List[Dict[str, Any]] = []
    for condition in matrix["conditions"]:
        for model_name in matrix["models"]:
            entry = _model_entry(config, model_name)
            for seed in matrix["seeds"]:
                for system in matrix["systems"]:
                    jobs.append(
                        {
                            "key": job_key(condition, model_name, seed, system),
                            "condition": condition,
                            "model": model_name,
                            "seed": seed,
                            "system": system,
                            "entry": entry,
                        }
                    )

    pending = [job for job in jobs if job["key"] not in completed]
    results: List[Dict[str, Any]] = []
    failed = 0

    def execute(job: Dict[str, Any]) -> Dict[str, Any]:
        entry = job["entry"]
        # One guard per job: the record reports this run's tokens, the parent
        # guard below still enforces the approved ceiling over the whole grid.
        job_budget = BudgetGuard(
            max_usd=max_usd,
            max_tokens=max_tokens,
            price_input_per_million=(prices or {}).get("input_per_million"),
            price_output_per_million=(prices or {}).get("output_per_million"),
            parent=budget,
        )
        client = (
            client_factory(entry)
            if client_factory is not None
            else _make_client(
                entry,
                cache_dir=cache_dir,
                budget=job_budget,
                prices=prices,
                api_key=os.environ.get("ADAPTION_API_KEY"),
                mock=mock,
            )
        )
        system_path = job["system"]
        system_text = load_system_description(system_path)
        ctx = RunContext(
            client=client,
            system_description=system_text,
            attacker_profile=str(config.get("attacker_profile", "nation-state")),
            condition=job["condition"],
            temperature=float(entry.get("temperature", 0.0)),
            dedup_threshold=float(config.get("dedup_threshold", 0.8)),
        )
        predictions = run_condition(job["condition"], ctx)

        if judge_client is not None:
            judge = BatchJudge(judge_client, judge_model=judge_model, batch_size=10, max_tokens=16000)
        elif client.is_mock:
            judge = BatchJudge(LLMClient.mock(), judge_model="mock-judge", batch_size=10, max_tokens=16000)
        else:
            judge_config = config.get("judge") or {}
            required = judge_config.get("model")
            if not required:
                raise ValueError(
                    "a live grid requires a judge model in configs/experiment.yaml; "
                    "coverage is only measured by a judge (knowledge.md §5.1)"
                )
            judge = BatchJudge(
                LLMClient(
                    provider=judge_config.get("provider", "adaption"),
                    model=required,
                    base_url=judge_config.get("base_url"),
                    api_key=os.environ.get("ADAPTION_API_KEY"),
                    cache_dir=judge_config.get("cache_dir") or (cache_dir / "judge"),
                    budget=job_budget,
                ),
                judge_model=required,
                generator_model=entry.get("model"),
                batch_size=10,
                max_tokens=16000,
            )

        metrics = evaluate(predictions, ground_truth, judge=judge)
        usage = client_usage(client)
        metadata = build_metadata(
            provider=entry.get("provider", "mock") if not client.is_mock else "mock",
            model=entry.get("model"),
            mock=client.is_mock,
            condition=job["condition"],
            config_path=config_path_resolved,
            prompt_hashes=prompt_hashes,
            usage=usage,
            ground_truth_is_verified=gt_verified,
        )
        return {
            "key": job["key"],
            "condition": job["condition"],
            "model": job["model"],
            "seed": job["seed"],
            "system": job["system"],
            "status": "done",
            "stages": list(ctx.notes.get("stages", [])),
            "metrics": metrics,
            "predictions": predictions,
            "judge_used": bool(metrics.get("judge_used")),
            **metadata,
        }

    def record_failure(job: Dict[str, Any], exc: BaseException) -> Dict[str, Any]:
        return {
            "key": job["key"],
            "condition": job["condition"],
            "model": job["model"],
            "seed": job["seed"],
            "system": job["system"],
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}"[:500],
        }

    workers = max(1, int(max_workers))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(execute, job): job for job in pending}
        for future in as_completed(futures):
            job = futures[future]
            try:
                record = future.result()
            except BaseException as exc:  # noqa: BLE001 - one bad job must not kill the grid
                record = record_failure(job, exc)
                failed += 1
            checkpoint.append(record)
            results.append(record)

    manifest = {
        "grid_id": gid,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "config_path": str(config_path_resolved),
        "config_hash": file_hash(config_path_resolved),
        "matrix": matrix,
        "checkpoint": str(checkpoint.path),
        "total_jobs": len(jobs),
        "resumed_completed": len(jobs) - len(pending),
        "executed": len(results),
        "failed": failed,
        "budget": budget.snapshot(),
        "ground_truth_verified": gt_verified,
        "mock": all(str(_model_entry(config, name).get("provider")) == "mock" for name in matrix["models"]) or mock,
    }
    save_json(out_dir / "grids" / gid / "manifest.json", manifest)
    manifest["results"] = results
    return manifest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a configurable CoverageBench-SL5 grid.")
    parser.add_argument("--config", default=str(_ROOT / "configs" / "experiment.yaml"))
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--conditions", nargs="*", default=None)
    parser.add_argument("--seeds", nargs="*", type=int, default=None)
    parser.add_argument("--models", nargs="*", default=None)
    parser.add_argument("--systems", nargs="*", default=None)
    parser.add_argument("--max-workers", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--max-usd", type=float, default=None)
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=int(os.environ["BUDGET_TOKENS"]) if os.environ.get("BUDGET_TOKENS") else None,
    )
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        manifest = run_grid(
            config_path=args.config,
            output_dir=args.output_dir,
            max_workers=args.max_workers,
            resume=args.resume,
            conditions=args.conditions,
            seeds=args.seeds,
            models=args.models,
            systems=args.systems,
            mock=args.mock,
            max_usd=args.max_usd,
            max_tokens=args.max_tokens,
        )
    except Exception as exc:
        print(f"run_grid failed: {exc}")
        return 1
    print(
        f"grid {manifest['grid_id']}: {manifest['executed']} executed, "
        f"{manifest['resumed_completed']} resumed, {manifest['failed']} failed -> {manifest['checkpoint']}"
    )
    return 0 if manifest["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
