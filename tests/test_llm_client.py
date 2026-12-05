import json

import pytest

from src.models.llm_client import LLMClient, MockLLMClient, mock_client

RAND_CATEGORIES = {
    "Running Unauthorized Code",
    "Compromising Existing Credentials",
    "Undermining the Access Control System Itself",
    "Bypassing Primary Security System Altogether",
    "Nontrivial Access to Data or Networks",
    "Unauthorized Physical Access to Systems",
    "Supply Chain Attacks",
    "Human Intelligence",
    "AI-Specific Attack Vectors",
}


def test_instantiation_mock():
    c = LLMClient()
    assert c.is_mock is True
    assert c.provider == "mock"


def test_mock_classmethod():
    c = LLMClient.mock(seed=7)
    assert c.is_mock is True
    assert c.seed == 7


def test_mock_client_helper():
    c = mock_client(seed=1)
    assert c.is_mock is True


def test_mock_alias():
    assert MockLLMClient is LLMClient


def test_determinism_same_prompt():
    c1 = LLMClient(provider="mock", seed=42)
    c2 = LLMClient(provider="mock", seed=42)
    assert c1.complete("hello") == c2.complete("hello")


def test_complete_returns_valid_json():
    c = LLMClient(provider="mock", seed=1)
    data = json.loads(c.complete("test prompt"))
    assert isinstance(data, list)
    assert 2 <= len(data) <= 4
    for t in data:
        for f in ("id", "title", "category", "asset", "prerequisites", "capability_level", "in_scope", "sl5_controls"):
            assert f in t


def test_mock_output_is_marked_as_mock():
    """A result produced by the mock must be recognisable downstream."""
    c = LLMClient(provider="mock", seed=1)
    for t in json.loads(c.complete("test prompt")):
        assert t["mock"] is True


def test_mock_invents_no_control_codes():
    c = LLMClient(provider="mock", seed=3)
    for t in json.loads(c.complete("test prompt")):
        assert t["sl5_controls"] == []


def test_mock_does_not_imitate_rand_categories():
    c = LLMClient(provider="mock", seed=5)
    for t in json.loads(c.complete("test prompt")):
        assert t["category"] not in RAND_CATEGORIES


def test_chat():
    c = LLMClient(provider="mock", seed=2)
    data = json.loads(c.chat([{"role": "user", "content": "hi"}]))
    assert isinstance(data, list)


def test_responses_dict():
    resp = {"foo": "BAR-RESPONSE", "bar": "OTHER"}
    c = LLMClient(provider="mock", seed=3, responses=resp)
    assert c.complete("please foo now") == "BAR-RESPONSE"
    assert c.complete("Please FOO now") == "BAR-RESPONSE"


def test_responses_dict_default():
    c = LLMClient(provider="mock", seed=3, responses={"zzz": "NEVER"})
    assert isinstance(json.loads(c.complete("no key here")), list)


def test_is_mock_false_for_others():
    assert LLMClient(provider="openai", api_key="x").is_mock is False


def test_nonmock_without_key_raises():
    c = LLMClient(provider="openai")
    with pytest.raises((ImportError, RuntimeError)):
        c.complete("hi")


def test_local_provider_rejects_non_http_endpoint():
    c = LLMClient(provider="local", base_url="file:///tmp/model", model="llama3")
    with pytest.raises(RuntimeError) as excinfo:
        c.complete("hi")
    assert "http" in str(excinfo.value)
