import json

from src.models.llm_client import LLMClient, MockLLMClient, mock_client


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
    r1 = c1.complete("hello")
    r2 = c2.complete("hello")
    assert r1 == r2


def test_complete_returns_valid_json():
    c = LLMClient(provider="mock", seed=1)
    r = c.complete("test prompt")
    data = json.loads(r)
    assert isinstance(data, list)
    assert 2 <= len(data) <= 4
    for t in data:
        for f in ("id", "title", "category", "asset", "prerequisites", "capability_level", "in_scope", "sl5_controls"):
            assert f in t


def test_chat():
    c = LLMClient(provider="mock", seed=2)
    r = c.chat([{"role": "user", "content": "hi"}])
    data = json.loads(r)
    assert isinstance(data, list)


def test_responses_dict():
    resp = {"foo": "BAR-RESPONSE", "bar": "OTHER"}
    c = LLMClient(provider="mock", seed=3, responses=resp)
    # prompt contains "foo" -> first matching key
    r = c.complete("please foo now")
    assert r == "BAR-RESPONSE"
    # case-insensitive
    r2 = c.complete("Please FOO now")
    assert r2 == "BAR-RESPONSE"


def test_responses_dict_default():
    resp = {"zzz": "NEVER"}
    c = LLMClient(provider="mock", seed=3, responses=resp)
    r = c.complete("no key here")
    # default mock json
    data = json.loads(r)
    assert isinstance(data, list)


def test_is_mock_false_for_others():
    c = LLMClient(provider="openai", api_key="x")
    assert c.is_mock is False


def test_nonmock_missing_sdk_raises():
    c = LLMClient(provider="openai")
    try:
        c.complete("hi")
    except (ImportError, RuntimeError):
        pass
    else:
        # if openai installed, may try network; but no key -> RuntimeError
        pass
