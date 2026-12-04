import json

from src.models.llm_client import LLMClient
from src.models.critic import build_critique_prompt, parse_critique, ThreatCritic, critique_threats, revise_threats


def test_build_critique_prompt_contains():
    threats = [{"id": "V1", "title": "t"}]
    p = build_critique_prompt(threats, system_description="SYS", attacker_profile="insider")
    assert "SYS" in p
    assert "insider" in p
    assert "V1" in p


def test_parse_critique_valid():
    obj = {"accepted": [{"id": "A"}], "rejected": [{"id": "B"}], "feedback": "ok", "revised": [{"id": "A"}]}
    text = json.dumps(obj)
    res = parse_critique(text)
    assert res["accepted"] == [{"id": "A"}]
    assert res["rejected"] == [{"id": "B"}]
    assert res["feedback"] == "ok"
    assert res["revised"] == [{"id": "A"}]


def test_parse_critique_code_fence():
    obj = {"accepted": [], "rejected": [], "feedback": "x", "revised": []}
    text = "```\n" + json.dumps(obj) + "\n```"
    res = parse_critique(text)
    assert res["feedback"] == "x"


def test_parse_critique_fallback_accepts_all():
    threats = [{"id": "A"}, {"id": "B"}]
    res = parse_critique("garbage", threats=threats)
    assert res["accepted"] == threats
    assert res["revised"] == threats


def test_parse_critique_fallback_no_threats():
    res = parse_critique("garbage")
    assert res == {"accepted": [], "rejected": [], "feedback": "", "revised": []}


def test_critique_with_mock_responses():
    critique_obj = {"accepted": [{"id": "A"}], "rejected": [], "feedback": "fine", "revised": [{"id": "A"}]}
    c = LLMClient(provider="mock", seed=1, responses={"threats": json.dumps(critique_obj)})
    threats = [{"id": "A", "title": "t"}]
    res = critique_threats(c, threats, system_description="sys")
    assert res["accepted"] == [{"id": "A"}]
    assert res["feedback"] == "fine"


def test_revise_with_mock():
    critique_obj = {"accepted": [{"id": "A"}], "rejected": [], "feedback": "f", "revised": [{"id": "A", "title": "revised"}]}
    c = LLMClient(provider="mock", seed=1, responses={"threats": json.dumps(critique_obj)})
    threats = [{"id": "A", "title": "orig"}]
    out = revise_threats(c, threats)
    assert out == [{"id": "A", "title": "revised"}]


def test_threat_critic_class():
    critique_obj = {"accepted": [{"id": "A"}], "rejected": [], "feedback": "f", "revised": [{"id": "A"}]}
    c = LLMClient(provider="mock", seed=1, responses={"threats": json.dumps(critique_obj)})
    critic = ThreatCritic(c)
    r = critic.critique([{"id": "A"}])
    assert "accepted" in r
    rv = critic.revise([{"id": "A"}])
    assert isinstance(rv, list)
