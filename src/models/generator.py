"""Threat generation helpers for CoverageBench-SL5."""

from __future__ import annotations

import json
import re
from typing import Any, List, Optional

from src.core.threat_graph import normalize_threat


def build_prompt(
    system_description: Any,
    attacker_profile: str = "nation-state",
    strategy: str = "single-pass",
) -> str:
    sd = "" if system_description is None else str(system_description)
    return (
        "You are a threat-modeling expert. Generate a list of atomic threats as a JSON array.\n"
        f"Attacker profile: {attacker_profile}\n"
        f"Strategy: {strategy}\n"
        "Each threat must be a JSON object with fields: id, title, category, asset, "
        "prerequisites (list), capability_level, in_scope (bool), sl5_controls (list).\n"
        "Return ONLY a JSON array, no extra text.\n"
        f"System description:\n{sd}\n"
    )


def parse_threats(text: Any) -> List[dict]:
    if text is None:
        return []
    s = text if isinstance(text, str) else str(text)
    candidates: List[str] = []
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.DOTALL | re.IGNORECASE)
    if fence:
        candidates.append(fence.group(1))
    start = s.find("[")
    end = s.rfind("]")
    if start != -1 and end != -1 and end > start:
        candidates.append(s[start : end + 1])
    candidates.append(s)
    for c in candidates:
        try:
            data = json.loads(c)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, list):
            out: List[dict] = []
            for item in data:
                if isinstance(item, dict):
                    out.append(dict(item))
                else:
                    out.append({"title": str(item)})
            return out
    return []


def _node_to_dict(node: Any) -> dict:
    return {
        "id": getattr(node, "id", ""),
        "title": getattr(node, "title", ""),
        "category": getattr(node, "category", ""),
        "asset": getattr(node, "asset", ""),
        "prerequisites": list(getattr(node, "prerequisites", []) or []),
        "capability_level": getattr(node, "capability_level", "unknown"),
        "in_scope": bool(getattr(node, "in_scope", True)),
        "sl5_controls": list(getattr(node, "sl5_controls", []) or []),
    }


class ThreatGenerator:
    def __init__(
        self,
        client: Any,
        system_description: str = "",
        attacker_profile: str = "nation-state",
        temperature: float = 0.0,
    ) -> None:
        self.client = client
        self.system_description = system_description
        self.attacker_profile = attacker_profile
        self.temperature = float(temperature)

    def generate(
        self,
        system_description: Optional[str] = None,
        attacker_profile: Optional[str] = None,
        strategy: str = "single-pass",
        n: Optional[int] = None,
        prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> List[dict]:
        sd = self.system_description if system_description is None else system_description
        ap = self.attacker_profile if attacker_profile is None else attacker_profile
        temp = kwargs.pop("temperature", self.temperature)
        call_kwargs: dict = {"temperature": temp}
        if "max_tokens" in kwargs:
            call_kwargs["max_tokens"] = kwargs.pop("max_tokens")
        system = kwargs.pop("system", None)
        if system is not None:
            call_kwargs["system"] = system

        prompt_text = prompt if prompt is not None else build_prompt(sd, ap, strategy)
        text = self.client.complete(prompt_text, **call_kwargs)
        raw_threats = parse_threats(text)
        normalized: List[dict] = []
        for t in raw_threats:
            node = normalize_threat(t)
            normalized.append(_node_to_dict(node))
        if n is not None:
            try:
                normalized = normalized[: int(n)]
            except (TypeError, ValueError):
                pass
        return normalized


def generate_threats(
    client: Any,
    system_description: Any,
    attacker_profile: str = "nation-state",
    **kwargs: Any,
) -> List[dict]:
    temperature = kwargs.pop("temperature", 0.0)
    gen = ThreatGenerator(
        client,
        system_description="" if system_description is None else str(system_description),
        attacker_profile=attacker_profile,
        temperature=temperature,
    )
    return gen.generate(system_description=system_description, attacker_profile=attacker_profile, **kwargs)


generate = generate_threats
