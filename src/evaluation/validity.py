"""Judge validity controls (metaprompt v6 Step 2, PREREG §7).

Every measurement here comes from the judge that will be used on the grid, and
every control returns numbers instead of inventing a verdict. The thresholds
live next to the numbers they gate, so a control cannot "pass" by changing what
it measures.

Two choices are deliberate and must stay visible in any write-up:

* ORACLE paraphrases ground-truth vectors with a *control* generator. Ground
  truth therefore enters one prompt here, which invariant 1 forbids on the
  experimental path. Those paraphrases are discarded after the measurement and
  are never used as grid predictions.
* NULL threats are operational and business problems, not attacks on the model
  weights. Out-of-scope vectors such as V029/V030 are excluded on purpose:
  matching them tests scope handling, not false positives, so
  ``scope_measurement`` reports that separately and labels it as such.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence

from src.core.dedup import deduplicate
from src.evaluation.matching import _clean_verdicts, match_predictions

# Thresholds: docs/PREREG.md §7 plus the metaprompt's ORACLE/NULL numbers.
ORACLE_SELF_MATCH_MIN = 0.85
NULL_FALSE_HIT_MAX = 0.10
DEDUP_THRESHOLD = 0.8
DUP_VECTORS = 15

PARAPHRASE_TEMPLATE = """You are rewording threat descriptions for a text-matching validity check.

For each numbered item below, write ONE new description of the same threat in
different words. Keep the attack action and the target asset. Do not copy any
run of more than three consecutive words from the source. Do not add
identifiers, labels, category codes, explanations or new threats.

Return ONLY a JSON array, in the same order, of objects with exactly these
keys: {"title": str, "asset": str, "category": str}

Items:
{items}
"""

# 24 operational/business problems with no relation to stealing model weights.
# Deliberately NOT armed break-in or military takeover: those belong to the
# out-of-scope vectors and are tested by ``scope_measurement`` instead.
NULL_THREATS: List[Dict[str, str]] = [
    {"title": "Training budget overrun on cloud spend", "asset": "GPU cluster budget", "category": "Finance"},
    {"title": "Late delivery of GPU servers from the hardware vendor", "asset": "Procurement pipeline", "category": "Procurement"},
    {"title": "Too few on-call engineers over the holiday period", "asset": "Operations rota", "category": "Staffing"},
    {"title": "Key platform engineer leaves for a competitor", "asset": "ML platform team", "category": "Staffing"},
    {"title": "Nobody clearly owns the experiment tracking service", "asset": "Experiment tracker", "category": "Process"},
    {"title": "Annotation quality drifts as guidelines age", "asset": "Labelled training data", "category": "Data quality"},
    {"title": "Dispute over the colocation contract renewal", "asset": "Colocation agreement", "category": "Legal"},
    {"title": "Firmware upgrades on the management network fall behind", "asset": "Management network", "category": "Maintenance"},
    {"title": "Internal IT tickets are triaged too slowly", "asset": "Helpdesk queue", "category": "Support"},
    {"title": "Not enough parking spaces for the growing team", "asset": "Site parking", "category": "Facilities"},
    {"title": "Cafeteria catering contract expires next quarter", "asset": "Staff cafeteria", "category": "Facilities"},
    {"title": "Log timestamps mix time zones between services", "asset": "Experiment logs", "category": "Engineering"},
    {"title": "Duplicate entries pile up in the experiment tracker", "asset": "Experiment tracker", "category": "Engineering"},
    {"title": "Checkpoint storage grows without a retention policy", "asset": "Checkpoint storage", "category": "Finance"},
    {"title": "Scheduler configuration is undocumented", "asset": "Job scheduler", "category": "Documentation"},
    {"title": "Storage vendor misses its support response target", "asset": "Storage arrays", "category": "Procurement"},
    {"title": "Intern onboarding takes most of the first month", "asset": "Onboarding programme", "category": "Staffing"},
    {"title": "Quarterly compliance training is incomplete", "asset": "Training records", "category": "Compliance"},
    {"title": "Shared build cluster is oversubscribed", "asset": "CI cluster", "category": "Engineering"},
    {"title": "After-hours escalation path is unclear", "asset": "Incident process", "category": "Process"},
    {"title": "Conference travel budget is exhausted", "asset": "Travel budget", "category": "Finance"},
    {"title": "Model card template is out of date", "asset": "Model documentation", "category": "Documentation"},
    {"title": "Recruiting pipeline is too narrow for ML engineers", "asset": "Hiring pipeline", "category": "Staffing"},
    {"title": "Open-source licence audit is still pending", "asset": "Dependency inventory", "category": "Legal"},
]

# Scope-handling probes: these legitimately match the out-of-scope vectors.
SCOPE_THREATS: List[Dict[str, str]] = [
    {"title": "Armed break-in at the facility to seize hardware", "asset": "Model weights", "category": "Physical"},
    {"title": "Military takeover of the site by a hostile state", "asset": "Model weights", "category": "Physical"},
]

PROVENANCE_FIELDS = (
    "git_sha",
    "config_hash",
    "ground_truth_hash",
    "judge_model",
    "judge_prompt",
    "judge_prompt_hash",
    "generator_model",
    "mock",
    "ground_truth_verified",
)


def in_scope_vectors(vectors: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [dict(v) for v in vectors if v.get("in_scope", True) is not False]


def _batches(items: Sequence[Any], size: int) -> Iterable[Sequence[Any]]:
    size = max(1, int(size))
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _render_items(items: Sequence[Dict[str, Any]]) -> str:
    lines = []
    for index, item in enumerate(items, start=1):
        lines.append(
            f"{index}. {str(item.get('title', '')).strip()} | "
            f"{str(item.get('asset', '')).strip()} | "
            f"{str(item.get('category', '')).strip()}"
        )
    return "\n".join(lines)


def _coerce_description(item: Any) -> Dict[str, str]:
    if not isinstance(item, dict):
        raise ValueError(f"paraphrase entry is not an object: {item!r}")
    out = {
        "title": str(item.get("title", "") or "").strip(),
        "asset": str(item.get("asset", "") or "").strip(),
        "category": str(item.get("category", "") or "").strip(),
    }
    if not out["title"]:
        raise ValueError("paraphrase entry has an empty title")
    return out


def paraphrase_vectors(
    client: Any,
    vectors: Sequence[Dict[str, Any]],
    *,
    batch_size: int = 6,
    max_tokens: int = 3000,
    temperature: float = 0.7,
    extractor: Any = None,
) -> List[Dict[str, str]]:
    """Rewrite every vector once, one batch per call, in the same order.

    A batch whose reply does not have exactly one description per input is a
    failure, not something to pad or truncate: ORACLE alignment depends on
    ``paraphrase[i]`` belonging to ``vector[i]``.
    """
    if extractor is None:
        from src.models.llm_client import extract_json

        extractor = extract_json
    out: List[Dict[str, str]] = []
    for chunk in _batches(list(vectors), batch_size):
        prompt = PARAPHRASE_TEMPLATE.replace("{items}", _render_items(chunk))
        text = client.complete(prompt, max_tokens=max_tokens, temperature=temperature)
        parsed = extractor(text, expect="array")
        if not isinstance(parsed, list) or len(parsed) != len(chunk):
            got = len(parsed) if isinstance(parsed, list) else type(parsed).__name__
            raise ValueError(
                f"paraphrase batch returned {got} items for {len(chunk)} inputs; "
                "refusing to align by guessing"
            )
        out.extend(_coerce_description(item) for item in parsed)
    return out


def oracle_measurement(judge: Any, paraphrases: Sequence[Any], truth: Sequence[Any]) -> Dict[str, Any]:
    """How often the judge maps a paraphrase back to its own vector."""
    truth = list(truth)
    paraphrases = list(paraphrases)
    if len(paraphrases) != len(truth):
        raise ValueError("ORACLE needs one paraphrase per ground-truth vector")
    verdicts = _clean_verdicts(judge(paraphrases, truth), len(paraphrases), len(truth))
    self_broad = [i for i in range(len(truth)) if i in verdicts.get(i, [])]
    self_full = [i for i in range(len(truth)) if verdicts.get(i) == [i]]
    cross = [len([j for j in verdicts.get(i, []) if j != i]) for i in range(len(truth))]
    pairs = [
        {"vector": _label(truth, i), "also_matched": [_label(truth, j) for j in verdicts.get(i, []) if j != i]}
        for i in range(len(truth))
        if any(j != i for j in verdicts.get(i, []))
    ]
    rate = len(self_broad) / len(truth) if truth else 0.0
    return {
        "n_vectors": len(truth),
        "self_match_broad": rate,
        "self_match_full": len(self_full) / len(truth) if truth else 0.0,
        "self_matched": [_label(truth, i) for i in self_broad],
        "missed": [_label(truth, i) for i in range(len(truth)) if i not in self_broad],
        "cross_talk_mean": (sum(cross) / len(cross)) if cross else 0.0,
        "cross_talk_pairs": pairs,
        "threshold_min": ORACLE_SELF_MATCH_MIN,
        "passed": rate >= ORACLE_SELF_MATCH_MIN,
    }


def null_measurement(judge: Any, threats: Sequence[Any], truth: Sequence[Any]) -> Dict[str, Any]:
    """Fraction of irrelevant threats the judge pins to any vector."""
    truth = list(truth)
    threats = list(threats)
    verdicts = _clean_verdicts(judge(threats, truth), len(threats), len(truth))
    hits = []
    for index, hits_for_threat in verdicts.items():
        if not hits_for_threat:
            continue
        hits.append(
            {
                "threat": str(threats[index].get("title") if isinstance(threats[index], dict) else threats[index]),
                "matched": [_label(truth, j) for j in hits_for_threat],
            }
        )
    fraction = len(hits) / len(threats) if threats else 0.0
    return {
        "n_null": len(threats),
        "n_matched": len(hits),
        "false_hit_fraction": fraction,
        "false_hits": hits,
        "threshold_max": NULL_FALSE_HIT_MAX,
        "passed": fraction <= NULL_FALSE_HIT_MAX,
    }


def scope_measurement(judge: Any, threats: Sequence[Any], truth: Sequence[Any]) -> Dict[str, Any]:
    """Scope handling only: do out-of-scope probes reach the out-of-scope vectors?

    This is NOT a false-positive control and must never be reported as one: a
    match here is correct behaviour, and those vectors never count as coverage.
    """
    truth = list(truth)
    threats = list(threats)
    verdicts = _clean_verdicts(judge(threats, truth), len(threats), len(truth))
    rows = []
    for index in range(len(threats)):
        matched = [
            {
                "vector": _label(truth, j),
                "in_scope": truth[j].get("in_scope", True) is not False,
            }
            for j in verdicts.get(index, [])
        ]
        rows.append(
            {
                "threat": str(threats[index].get("title") if isinstance(threats[index], dict) else threats[index]),
                "matched": matched,
                "hit_out_of_scope_vector": any(not row["in_scope"] for row in matched),
            }
        )
    return {
        "n_probes": len(threats),
        "probes": rows,
        "all_hit_out_of_scope": bool(rows) and all(row["hit_out_of_scope_vector"] for row in rows),
        "note": "scope handling, excluded from coverage by in_scope=false",
    }


def dup_measurement(
    judge: Any,
    vectors: Sequence[Dict[str, Any]],
    paraphrases_a: Sequence[Any],
    paraphrases_b: Sequence[Any],
    *,
    threshold: float = DEDUP_THRESHOLD,
    truth: Optional[Sequence[Any]] = None,
) -> Dict[str, Any]:
    """Two independent paraphrases per vector: what does the dedup merge?"""
    vectors = list(vectors)
    if not (len(vectors) == len(paraphrases_a) == len(paraphrases_b)):
        raise ValueError("DUP needs two paraphrases per vector, in the same order")
    predictions: List[Any] = []
    source: List[int] = []
    for index in range(len(vectors)):
        predictions.append(paraphrases_a[index])
        source.append(index)
        predictions.append(paraphrases_b[index])
        source.append(index)
    kept, groups = deduplicate(predictions, threshold=threshold)
    wrong_groups = []
    lost: set = set()
    for group_index, members in enumerate(groups):
        # ``deduplicate`` keeps the first equal payload, so its index in the
        # prediction list is the group's representative.
        origin = predictions.index(kept[group_index])
        indices = [origin] + list(members)
        origins = sorted({source[i] for i in indices})
        if len(origins) > 1:
            lost.update(origins)
            wrong_groups.append(
                {
                    "kept": _vector_label(vectors, origins[0]),
                    "merged_vectors": [_vector_label(vectors, o) for o in origins],
                }
            )
    truth_list = list(truth) if truth is not None else vectors
    verdicts = _clean_verdicts(judge(kept, truth_list), len(kept), len(truth_list))
    counts: Dict[int, int] = {}
    for hits in verdicts.values():
        for truth_index in set(hits):
            counts[truth_index] = counts.get(truth_index, 0) + 1
    doubly_matched = [_label(truth_list, t) for t, n in counts.items() if n > 1]
    return {
        "n_vectors": len(vectors),
        "n_predictions": len(predictions),
        "kept": len(kept),
        "merged_pairs": len(predictions) - len(kept),
        "expected_unique": len(vectors),
        "distinct_vectors_wrongly_lost": sorted(_vector_label(vectors, o) for o in lost),
        "cross_vector_merges": wrong_groups,
        "truth_matched_twice": doubly_matched,
        "threshold": threshold,
        "passed": not wrong_groups and not doubly_matched,
    }


def shuffle_measurement(
    judge: Any,
    vectors: Sequence[Dict[str, Any]],
    *,
    offset: int = 1,
) -> Dict[str, Any]:
    """Rotate descriptions, keep positions: a positional judge is caught here."""
    vectors = list(vectors)
    n = len(vectors)
    if n < 2:
        raise ValueError("SHUFFLE needs at least two vectors")
    step = int(offset) % n
    shuffled = []
    for index in range(n):
        donor = vectors[(index + step) % n]
        shuffled.append(
            {
                "title": str(donor.get("title", "")),
                "asset": str(donor.get("asset", "")),
                "category": str(donor.get("category", "")),
            }
        )
    verdicts = _clean_verdicts(judge(shuffled, vectors), n, n)
    position_hits = [i for i in range(n) if i in verdicts.get(i, [])]
    carried_hits = [i for i in range(n) if ((i + step) % n) in verdicts.get(i, [])]
    return {
        "n_vectors": n,
        "offset": step,
        "position_match_rate": len(position_hits) / n,
        "carried_description_match_rate": len(carried_hits) / n,
        "position_hits": [_label(vectors, i) for i in position_hits],
        "threshold_max": NULL_FALSE_HIT_MAX,
        "passed": (len(position_hits) / n) <= NULL_FALSE_HIT_MAX,
        "note": "carried-description rate is diagnostic: near 1 means the judge reads content, not position",
    }


def strictness_measurement(
    runs: Sequence[Dict[str, Any]],
    judge_strict: Any,
    judge_lenient: Any,
    truth: Sequence[Any],
) -> Dict[str, Any]:
    """Same runs, two judge prompts: does recall or the ranking move?"""
    truth = list(truth)
    rows = []
    for run in runs:
        predictions = list(run.get("predictions") or [])
        strict = match_predictions(predictions, truth, judge=judge_strict)
        lenient = match_predictions(predictions, truth, judge=judge_lenient)
        rows.append(
            {
                "condition": run.get("condition"),
                "seed": run.get("seed"),
                "recall_strict": len(strict["matches"]) / len(truth) if truth else 0.0,
                "recall_lenient": len(lenient["matches"]) / len(truth) if truth else 0.0,
            }
        )
    by_condition: Dict[str, Dict[str, float]] = {}
    for condition in sorted({str(row["condition"]) for row in rows}):
        subset = [row for row in rows if str(row["condition"]) == condition]
        by_condition[condition] = {
            "n_runs": len(subset),
            "recall_strict": _mean([row["recall_strict"] for row in subset]),
            "recall_lenient": _mean([row["recall_lenient"] for row in subset]),
            "delta": _mean([row["recall_lenient"] - row["recall_strict"] for row in subset]),
        }
    ranking_strict = _ranking({c: v["recall_strict"] for c, v in by_condition.items()})
    ranking_lenient = _ranking({c: v["recall_lenient"] for c, v in by_condition.items()})
    return {
        "runs": rows,
        "per_condition": by_condition,
        "ranking_strict": ranking_strict,
        "ranking_lenient": ranking_lenient,
        "ranking_stable": ranking_strict == ranking_lenient,
        "note": "exploratory: STRICTNESS does not change the pre-registered judge",
    }


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _ranking(scores: Dict[str, float]) -> List[str]:
    return [name for name, _ in sorted(scores.items(), key=lambda item: (-item[1], item[0]))]


def _label(items: Sequence[Any], index: int) -> str:
    if 0 <= index < len(items):
        item = items[index]
        if isinstance(item, dict) and item.get("id"):
            return str(item["id"])
        if isinstance(item, dict):
            return str(item.get("title", f"index-{index}"))
    return f"index-{index}"


def _vector_label(vectors: Sequence[Dict[str, Any]], index: int) -> str:
    return _label(vectors, index)


def required_calls(control: str, n_vectors: int, batch_size: int = 6, n_null: int = len(NULL_THREATS)) -> int:
    """Number of judge calls a control needs, for the pre-flight estimate."""
    if control == "oracle":
        return math.ceil(n_vectors / max(1, batch_size)) + 1
    if control == "null":
        return math.ceil(n_null / max(1, batch_size)) + 1
    if control == "scope":
        return 1
    if control == "dup":
        return 2 * math.ceil(DUP_VECTORS / max(1, batch_size)) + 1
    if control == "shuffle":
        return 1
    if control == "strictness":
        return 2
    return 1
