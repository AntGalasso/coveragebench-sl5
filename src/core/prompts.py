"""Versioned prompt files, one per experimental condition (T2-PROMPTS).

Prompts live in ``prompts/`` and are identified by condition (``c0``..``c8``)
and by judge version (``judge_v1``). They are loaded as text and rendered by
replacing two explicit placeholders, so the JSON braces in the prompt never go
through ``str.format``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

CONDITIONS = tuple(f"C{i}" for i in range(9))
JUDGE_PROMPT = "judge_v1"

SYSTEM_PLACEHOLDER = "{{SYSTEM_DESCRIPTION}}"
PROFILE_PLACEHOLDER = "{{ATTACKER_PROFILE}}"


class MissingPromptError(FileNotFoundError):
    """A condition prompt is missing: the pipeline must not fall back to another one."""


def prompt_name(condition: str) -> str:
    return str(condition).strip().lower()


def prompt_path(name: str) -> Path:
    return PROMPTS_DIR / f"{prompt_name(name)}.txt"


def load_prompt(name: str) -> str:
    path = prompt_path(name)
    if not path.is_file():
        raise MissingPromptError(f"prompt not found: {path}")
    return path.read_text(encoding="utf-8")


def prompt_hash(name: str) -> str:
    return hashlib.sha256(load_prompt(name).encode("utf-8")).hexdigest()


def render_prompt(name: str, system_description: str = "", attacker_profile: str = "") -> str:
    text = load_prompt(name)
    if SYSTEM_PLACEHOLDER in text:
        text = text.replace(SYSTEM_PLACEHOLDER, str(system_description or ""))
    if PROFILE_PLACEHOLDER in text:
        text = text.replace(PROFILE_PLACEHOLDER, str(attacker_profile or ""))
    return text


def all_prompt_hashes(conditions=CONDITIONS) -> Dict[str, str]:
    return {condition: prompt_hash(condition) for condition in conditions}
