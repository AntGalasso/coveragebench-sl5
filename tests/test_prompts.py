"""Each condition must have its own real prompt (T2-PROMPTS)."""

import pytest

from src.core.prompts import (
    CONDITIONS,
    JUDGE_PROMPT,
    MissingPromptError,
    load_prompt,
    prompt_hash,
    render_prompt,
)


def test_one_prompt_per_condition():
    texts = [load_prompt(condition) for condition in CONDITIONS]
    assert len(texts) == 9
    assert all(text.strip() for text in texts)


def test_condition_prompts_are_distinct():
    hashes = {prompt_hash(condition) for condition in CONDITIONS}
    assert len(hashes) == 9


def test_prompts_name_their_condition():
    for condition in CONDITIONS:
        assert condition.lower() in load_prompt(condition).lower()


def test_placeholders_are_filled():
    rendered = render_prompt("c6", system_description="SYS-TEXT", attacker_profile="insider")
    assert "SYS-TEXT" in rendered
    assert "insider" in rendered
    assert "{{SYSTEM_DESCRIPTION}}" not in rendered
    assert "{{ATTACKER_PROFILE}}" not in rendered


def test_missing_prompt_raises():
    with pytest.raises(MissingPromptError):
        load_prompt("c99")


def test_judge_prompt_is_versioned_and_has_placeholders():
    text = load_prompt(JUDGE_PROMPT)
    assert "{{CANDIDATES}}" in text and "{{GROUND_TRUTH}}" in text
    assert "JSON" in text
    assert prompt_hash(JUDGE_PROMPT) == prompt_hash(JUDGE_PROMPT)
    assert prompt_hash(JUDGE_PROMPT) != prompt_hash("c0")
