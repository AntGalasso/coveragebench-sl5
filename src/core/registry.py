"""Declarative condition registry.

``CONDITION_REGISTRY`` is the single place where a condition is defined as an
ordered list of stage names. Runners never branch on the condition name: they
ask for the pipeline and execute it. Adding a condition is a dictionary entry,
not a code path.
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from src.core.pipeline import STAGE_REGISTRY, RunContext, Stage

# C0 single pass; C4 attack tree + critic; C6 full pipeline (PREREG section 3).
CONDITION_REGISTRY: Dict[str, Tuple[str, ...]] = {
    "C0": ("generate",),
    "C1": ("decompose",),
    "C2": ("decompose", "critic"),
    "C3": ("decompose", "attack-tree"),
    "C4": ("attack-tree", "critic"),
    "C5": ("decompose", "attack-tree", "critic"),
    "C6": ("decompose", "attack-tree", "critic", "atomic-dedup", "verify"),
    "C7": ("decompose", "attack-tree", "critic", "atomic-dedup"),
    "C8": ("decompose", "attack-tree", "critic", "atomic-dedup", "critic", "verify"),
}

CONDITIONS: Tuple[str, ...] = tuple(sorted(CONDITION_REGISTRY))


class UnknownConditionError(KeyError):
    def __init__(self, condition: str) -> None:
        super().__init__(f"unknown condition {condition!r}; known: {', '.join(CONDITIONS)}")


def get_pipeline(condition: str) -> List[Stage]:
    key = str(condition).strip().upper()
    if key not in CONDITION_REGISTRY:
        raise UnknownConditionError(condition)
    return [STAGE_REGISTRY[name]() for name in CONDITION_REGISTRY[key]]


def stage_names(condition: str) -> List[str]:
    key = str(condition).strip().upper()
    if key not in CONDITION_REGISTRY:
        raise UnknownConditionError(condition)
    return list(CONDITION_REGISTRY[key])


def run_condition(
    condition: str,
    ctx: RunContext,
    initial: Sequence[Dict] | None = None,
) -> List[Dict]:
    """Execute a condition from the registry; returns the final threat list."""
    ctx.condition = str(condition).strip().upper()
    threats: List[Dict] = list(initial or [])
    executed: List[str] = []
    for stage in get_pipeline(ctx.condition):
        threats = stage.apply(threats, ctx)
        executed.append(stage.name)
    ctx.notes["stages"] = executed
    return threats
