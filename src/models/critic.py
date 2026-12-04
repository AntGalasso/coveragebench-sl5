"""Threat critic helpers for CoverageBench-SL5."""

from __future__ import annotations

import json
import re
from typing import Any, List


def _threats_to_text(threats: Any) -> str:
    try:
        return json.dumps(threats, default=str)
    except (TypeError, ValueError):
        return str(threats)


def build_critique_prompt(
    threats: Any,
    system_description: str = "",
    attacker_profile: str = "",
) -> str:
    sd = "" if system_description is None else str(system_description)
    ap = "" if attacker_profile is None else str(attacker_profile)
    return (
        "You are a critical reviewer of threat models. Review the following threats.\n"
        f"Attacker profile: {ap}\n"
        f"System description:\n{sd}\n"
        "Threats (JSON):\n"
        f"{_threats_to_text(threats)}\n"
        "Return a JSON object with keys: accepted (list), rejected (list), "
        "feedback (string), revised (list). "
        "accepted/revised contain threat objects. Return ONLY JSON.\n"
    )


def parse_critique(text: Any, threats: Any = None) -> dict:
    empty = {"accepted": [], "rejected": [], "feedback": "", "revised": []}
    if text is None:
        # fallback: accept all passed threats
        if threats is not None:
            ts = list(threats) if not isinstance(threats, (str, bytes)) else [threats]
            return {"accepted": ts, "rejected": [], "feedback": "", "revised": list(ts)}
        return empty
    s = text if isinstance(text, str) else str(text)

    candidates: List[str] = []
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.DOTALL | re.IGNORECASE)
    if fence:
        candidates.append(fence.group(1))
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(s[start : end + 1])
    candidates.append(s)

    for c in candidates:
        try:
            data = json.loads(c)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict):
            accepted = data.get("accepted", [])
            rejected = data.get("rejected", [])
            feedback = data.get("feedback", "")
            revised = data.get("revised", None)
            if not isinstance(accepted, list):
                accepted = [accepted] if accepted is not None else []
            if not isinstance(rejected, list):
                rejected = [rejected] if rejected is not None else []
            if not isinstance(feedback, str):
                feedback = "" if feedback is None else str(feedback)
            if revised is None:
                revised = list(accepted)
            if not isinstance(revised, list):
                revised = [revised]
            return {
                "accepted": accepted,
                "rejected": rejected,
                "feedback": feedback,
                "revised": revised,
            }

    # fallback: accept all passed threats
    if threats is not None:
        ts = list(threats) if not isinstance(threats, (str, bytes)) else [threats]
        return {"accepted": ts, "rejected": [], "feedback": "", "revised": list(ts)}
    return empty


class ThreatCritic:
    def __init__(self, client: Any) -> None:
        self.client = client

    def critique(
        self,
        threats: Any,
        system_description: str = "",
        attacker_profile: str = "",
    ) -> dict:
        prompt = build_critique_prompt(threats, system_description, attacker_profile)
        text = self.client.complete(prompt)
        return parse_critique(text, threats=threats)

    def revise(
        self,
        threats: Any,
        system_description: str = "",
        attacker_profile: str = "",
    ) -> List[dict]:
        res = self.critique(threats, system_description, attacker_profile)
        revised = res.get("revised")
        if not revised:
            revised = res.get("accepted", threats)
        if not isinstance(revised, list):
            revised = [revised]
        # normalize dict items
        out: List[dict] = []
        for item in revised:
            if isinstance(item, dict):
                out.append(dict(item))
            else:
                out.append({"title": str(item)})
        if not out:
            # fallback to original threats
            if isinstance(threats, (list, tuple)):
                for item in threats:
                    if isinstance(item, dict):
                        out.append(dict(item))
                    else:
                        out.append({"title": str(item)})
        return out


def critique_threats(
    client: Any,
    threats: Any,
    system_description: str = "",
    attacker_profile: str = "",
    **kwargs: Any,
) -> dict:
    critic = ThreatCritic(client)
    return critic.critique(threats, system_description, attacker_profile)


def revise_threats(
    client: Any,
    threats: Any,
    system_description: str = "",
    attacker_profile: str = "",
    **kwargs: Any,
) -> List[dict]:
    critic = ThreatCritic(client)
    return critic.revise(threats, system_description, attacker_profile)
