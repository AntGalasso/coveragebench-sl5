import json

from src.models.llm_client import LLMClient
from src.models.generator import build_prompt, parse_threats, ThreatGenerator, generate_threats, generate


def test_build_prompt_contains_inputs():
    p = build_prompt("SYSDESC", attacker_profile="insider", strategy="attack-tree")
    assert "SYSDESC" in p
    assert "insider" in p
    assert "attack-tree" in p


def test_parse_threats_plain():
    text = json.dumps([{"id": "V1", "title": "t"}])
    res = parse_threats(text)
    assert res == [{"id": "V1", "title": "t"}]


def test_parse_threats_code_fence():
    text = "```json\n" + json.dumps([{"id": "V2"}]) + "\n```"
    res = parse_threats(text)
    assert res == [{"id": "V2"}]


def test_parse_threats_fallback():
    assert parse_threats("not json") == []
    assert parse_threats(None) == []


def test_generate_with_mock():
    c = LLMClient(provider="mock", seed=5)
    threats = generate_threats(c, "system desc", attacker_profile="nation-state")
    assert isinstance(threats, list)
    assert len(threats) >= 2
    for t in threats:
        assert set(["id", "title", "category", "asset", "prerequisites", "capability_level", "in_scope", "sl5_controls"]).issubset(t.keys())


def test_generate_n_truncation():
    c = LLMClient(provider="mock", seed=5)
    threats = generate_threats(c, "system desc", n=1)
    assert len(threats) == 1


def test_threat_generator_class():
    c = LLMClient(provider="mock", seed=5)
    g = ThreatGenerator(c, system_description="sd", attacker_profile="criminal")
    t = g.generate(strategy="single-pass")
    assert isinstance(t, list)
    t2 = g.generate(n=2)
    assert len(t2) <= 2


def test_generate_alias():
    assert generate is generate_threats


def test_determinism_generate():
    c1 = LLMClient(provider="mock", seed=9)
    c2 = LLMClient(provider="mock", seed=9)
    a = generate_threats(c1, "sys")
    b = generate_threats(c2, "sys")
    assert a == b
