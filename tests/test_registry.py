"""Conditions are declarative stage lists, not if/elif branches."""

import pytest

from src.core.dedup import atomic_deduplicate, claim_key
from src.core.pipeline import RunContext
from src.core.registry import (
    CONDITION_REGISTRY,
    UnknownConditionError,
    get_pipeline,
    run_condition,
    stage_names,
)
from src.models.llm_client import LLMClient


def test_all_conditions_registered():
    assert set(CONDITION_REGISTRY) == {f"C{i}" for i in range(9)}


def test_c0_c4_c6_match_prereg():
    assert stage_names("C0") == ["generate"]
    assert stage_names("C4") == ["attack-tree", "critic"]
    assert stage_names("C6") == [
        "decompose",
        "attack-tree",
        "critic",
        "atomic-dedup",
        "verify",
    ]


def test_get_pipeline_builds_stages():
    stages = get_pipeline("C6")
    assert [stage.name for stage in stages] == stage_names("C6")


def test_unknown_condition_raises():
    with pytest.raises(UnknownConditionError):
        get_pipeline("C9")


def test_condition_names_are_case_insensitive():
    assert stage_names("c0") == ["generate"]


def _context(condition="C0"):
    return RunContext(client=LLMClient(provider="mock", seed=11), system_description="sys", condition=condition)


def test_run_condition_c0_returns_threats():
    threats = run_condition("C0", _context("C0"))
    assert len(threats) >= 2
    assert all(isinstance(t, dict) and t.get("title") for t in threats)


def test_run_condition_c6_is_atomic_and_deduplicated():
    ctx = _context("C6")
    threats = run_condition("C6", ctx)
    keys = [claim_key(t) for t in threats]
    assert len(keys) == len(set(keys))
    assert ctx.notes["stages"] == stage_names("C6")
    assert threats == [] or all(t.get("prerequisites") for t in threats)


def test_atomic_deduplicate_merges_same_claim():
    threats = [
        {"title": "Steal weights", "asset": "storage"},
        {"title": "steal  WEIGHTS", "asset": "storage"},
        {"title": "Phish staff", "asset": "people"},
    ]
    kept, groups = atomic_deduplicate(threats, threshold=0.99)
    assert len(kept) == 2
    assert groups[0] == [1]
    assert [claim_key(t) for t in kept] == ["steal weights|storage", "phish staff|people"]
