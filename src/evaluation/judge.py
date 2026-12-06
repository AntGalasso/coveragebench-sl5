"""Batch LLM judge for coverage matching (knowledge.md §5.1, PREREG §5).

One call judges every candidate against the whole ground truth: M x N atomic
comparisons per run become a single request, which is what makes a grid of
hundreds of runs affordable. Verdicts are cached on disk under
``(candidate_hash, gt_hash, judge_model, prompt_hash, schema_version)`` so a
resumed grid never re-pays for a judgement it already has.

The judge must come from a different model family than the generator; the
constructor refuses an obviously identical model unless the client is the mock.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from src.core.prompts import JUDGE_PROMPT, load_prompt

CANDIDATES_PLACEHOLDER = "{{CANDIDATES}}"
GROUND_TRUTH_PLACEHOLDER = "{{GROUND_TRUTH}}"

JUDGE_SCHEMA_VERSION = "judge-v1"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _field(obj: Any, name: str) -> str:
    if isinstance(obj, dict):
        return str(obj.get(name, "") or "")
    return str(getattr(obj, name, "") or "")


def canonical_items(items: Sequence[Any]) -> List[Dict[str, str]]:
    return [
        {
            "title": _field(item, "title").strip(),
            "asset": _field(item, "asset").strip(),
            "category": _field(item, "category").strip(),
        }
        for item in items
    ]


def _render_items(items: Sequence[Any], prefix: str) -> str:
    lines = []
    for index, item in enumerate(canonical_items(items), start=1):
        lines.append(
            f"{prefix}{index}: {item['title']} | {item['asset']} | {item['category']}"
        )
    return "\n".join(lines)


def _parse_label(value: Any, prefix: str) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value - 1 if value >= 1 else None
    text = str(value).strip().upper()
    if text.startswith(prefix) and text[len(prefix):].isdigit():
        return int(text[len(prefix):]) - 1
    if text.isdigit():
        return int(text) - 1
    return None


def parse_verdicts(payload: Any, n_candidates: int, n_truth: int) -> Dict[int, List[int]]:
    """Turn ``{"T1": ["G3"]}`` into ``{0: [2]}``; anything malformed is dropped."""
    verdicts: Dict[int, List[int]] = {}
    if not isinstance(payload, Mapping):
        return verdicts
    for key, values in payload.items():
        candidate = _parse_label(key, "T")
        if candidate is None or not (0 <= candidate < n_candidates):
            continue
        if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
            continue
        hits: List[int] = []
        for value in values:
            truth = _parse_label(value, "G")
            if truth is not None and 0 <= truth < n_truth and truth not in hits:
                hits.append(truth)
        if hits:
            verdicts[candidate] = sorted(hits)
    return verdicts


class BatchJudge:
    """Callable judge: ``judge(predictions, ground_truth) -> {pred_index: [truth_index]}``."""

    def __init__(
        self,
        client: Any,
        *,
        judge_model: Optional[str] = None,
        generator_model: Optional[str] = None,
        cache_dir: Any = None,
        prompt_name: str = JUDGE_PROMPT,
        prompt_text: Optional[str] = None,
        schema_version: str = JUDGE_SCHEMA_VERSION,
        max_tokens: int = 4096,
        temperature: float = 0.0,
        batch_size: int = 0,
    ) -> None:
        self.client = client
        self.judge_model = judge_model or getattr(client, "model", None) or (
            "mock" if getattr(client, "is_mock", False) else "unknown"
        )
        self.generator_model = generator_model
        if generator_model and judge_model and generator_model == judge_model:
            raise ValueError(
                "judge model must differ from the generator model (knowledge.md §5.1)"
            )
        self.prompt_name = prompt_name
        self.template = prompt_text if prompt_text is not None else load_prompt(prompt_name)
        self.prompt_hash = _sha(self.template)
        self.schema_version = schema_version
        self.max_tokens = int(max_tokens)
        self.temperature = float(temperature)
        self.batch_size = int(batch_size) if batch_size and batch_size > 0 else 0
        self.cache = None
        if cache_dir is not None:
            from src.models.llm_client import DiskCache

            self.cache = DiskCache(cache_dir)
        self.calls = 0
        self.cache_hits = 0
        self.empty_responses = 0
        self.parse_failures = 0
        self.last_error: Optional[str] = None
        self.last_prompt_hash = self.prompt_hash

    def reset_counters(self) -> None:
        self.calls = 0
        self.cache_hits = 0
        self.empty_responses = 0
        self.parse_failures = 0
        self.last_error = None

    # ------------------------------------------------------------------ #
    def _cache_key(self, candidate_hash: str, gt_hash: str) -> str:
        from src.models.llm_client import cache_key

        return cache_key(
            candidate_hash,
            gt_hash,
            self.judge_model,
            self.prompt_hash,
            self.schema_version,
        )

    def build_prompt(self, predictions: Sequence[Any], ground_truth: Sequence[Any]) -> str:
        return (
            self.template.replace(CANDIDATES_PLACEHOLDER, _render_items(predictions, "T"))
            .replace(GROUND_TRUTH_PLACEHOLDER, _render_items(ground_truth, "G"))
        )

    def __call__(
        self,
        predictions: Sequence[Any],
        ground_truth: Sequence[Any],
    ) -> Dict[int, List[int]]:
        predictions = list(predictions or [])
        ground_truth = list(ground_truth or [])
        if not predictions or not ground_truth:
            return {}
        candidate_hash = _sha(json.dumps(canonical_items(predictions), sort_keys=True))
        gt_hash = _sha(json.dumps(canonical_items(ground_truth), sort_keys=True))
        key = self._cache_key(candidate_hash, gt_hash)

        if self.cache is not None:
            hit = self.cache.get(key)
            if hit is not None and isinstance(hit.get("verdicts"), dict):
                self.cache_hits += 1
                return {
                    int(candidate): [int(t) for t in truths]
                    for candidate, truths in hit["verdicts"].items()
                }

        from src.models.llm_client import SchemaValidationError, extract_json

        bs = self.batch_size if self.batch_size > 0 else len(predictions)
        all_verdicts: Dict[int, List[int]] = {}
        had_error = False
        for start in range(0, len(predictions), bs):
            batch_preds = predictions[start : start + bs]
            prompt = self.build_prompt(batch_preds, ground_truth)
            try:
                text = self.client.complete(
                    prompt, max_tokens=self.max_tokens, temperature=self.temperature
                )
            except Exception as exc:  # a judge failure must not crash the grid
                self.last_error = f"{type(exc).__name__}"
                self.parse_failures += 1
                had_error = True
                continue
            if not text or not str(text).strip():
                self.last_error = "empty response"
                self.empty_responses += 1
                had_error = True
                continue
            try:
                payload = extract_json(text, expect="object")
            except SchemaValidationError as exc:
                self.last_error = f"schema: {exc}"
                self.parse_failures += 1
                had_error = True
                continue
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}"
                self.parse_failures += 1
                had_error = True
                continue
            self.calls += 1
            batch_verdicts = parse_verdicts(payload, len(batch_preds), len(ground_truth))
            for cand, truths in batch_verdicts.items():
                all_verdicts[cand + start] = truths

        if self.cache is not None and not had_error:
            self.cache.put(
                key,
                {
                    "verdicts": {str(k): list(v) for k, v in all_verdicts.items()},
                    "judge_model": self.judge_model,
                    "prompt_hash": self.prompt_hash,
                    "schema_version": self.schema_version,
                },
            )
        return all_verdicts
