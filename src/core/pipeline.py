"""Composable pipeline stages.

Each stage is a small object with ``apply(threats, ctx) -> threats``. Conditions
are lists of stage names in ``src/core/registry.py``; adding a stage or a
condition never touches a runner. Generating stages start from the condition's
own prompt file, so C0-C8 are genuinely distinct instructions, not if/elif
branches around one prompt.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Sequence

from src.core.attack_tree import AttackTree
from src.core.dedup import atomic_deduplicate
from src.core.prompts import render_prompt
from src.models.critic import ThreatCritic
from src.models.generator import ThreatGenerator
from src.models.verifier import ThreatVerifier


@dataclass
class RunContext:
    client: Any
    system_description: str = ""
    attacker_profile: str = "nation-state"
    condition: str = "C0"
    temperature: float = 0.0
    dedup_threshold: float = 0.8
    max_tokens: int = 2048
    notes: Dict[str, Any] = field(default_factory=dict)

    def generate(self, strategy: str, *, allow_empty_start: bool = True) -> List[Dict[str, Any]]:
        generator = ThreatGenerator(
            self.client,
            system_description=self.system_description,
            attacker_profile=self.attacker_profile,
            temperature=self.temperature,
        )
        prompt = render_prompt(self.condition, self.system_description, self.attacker_profile)
        return generator.generate(strategy=strategy, prompt=prompt, max_tokens=self.max_tokens)


class Stage:
    name = "stage"

    def apply(self, threats: Sequence[Dict[str, Any]], ctx: RunContext) -> List[Dict[str, Any]]:
        raise NotImplementedError


class GenerateStage(Stage):
    """Single-pass generation (C0)."""

    name = "generate"

    def apply(self, threats, ctx):
        return ctx.generate("single-pass")


class DecomposeStage(Stage):
    """Asset decomposition; starts the run when the list is empty."""

    name = "decompose"

    def apply(self, threats, ctx):
        if not threats:
            return ctx.generate("decompose")
        return list(threats)


class AttackTreeStage(Stage):
    """Build the tree; starts the run when the list is empty (C4)."""

    name = "attack-tree"

    def apply(self, threats, ctx):
        if not threats:
            threats = ctx.generate("attack-tree")
        AttackTree.from_threats(list(threats))
        return list(threats)


class CriticStage(Stage):
    name = "critic"

    def apply(self, threats, ctx):
        if not threats:
            return []
        critic = ThreatCritic(ctx.client)
        return critic.revise(
            list(threats),
            system_description=ctx.system_description,
            attacker_profile=ctx.attacker_profile,
        )


class AtomicDedupStage(Stage):
    """One atomic vector per record, then semantic dedup."""

    name = "atomic-dedup"

    def apply(self, threats, ctx):
        kept, _ = atomic_deduplicate(list(threats), threshold=ctx.dedup_threshold)
        return kept


class VerifyStage(Stage):
    name = "verify"

    def apply(self, threats, ctx):
        result = ThreatVerifier().verify_all(list(threats))
        return list(result.get("valid", []))


STAGE_REGISTRY = {
    "generate": GenerateStage,
    "decompose": DecomposeStage,
    "attack-tree": AttackTreeStage,
    "critic": CriticStage,
    "atomic-dedup": AtomicDedupStage,
    "verify": VerifyStage,
}


def stage_names(threats: Sequence[Any]) -> List[str]:
    return [getattr(t, "name", str(t)) for t in threats]
