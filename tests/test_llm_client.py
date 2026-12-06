"""Client tests. No network: every HTTP test talks to a local server on 127.0.0.1."""

import json
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from src.models.llm_client import (
    ADAPTION_ENV_KEY,
    BudgetExceededError,
    BudgetGuard,
    LLMClient,
    MockLLMClient,
    MissingCredentialError,
    ProviderError,
    SchemaValidationError,
    extract_json,
    mock_client,
)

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

API_PATH = "/chat/completions"
TEST_KEY = "unit-test-key"


# --------------------------------------------------------------------------- #
# Local server


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep pytest output clean
        pass

    def do_POST(self):  # noqa: N802
        server = self.server
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        server.requests.append({"path": self.path, "body": body, "headers": dict(self.headers)})
        server.hits += 1
        if server.delay:
            time.sleep(server.delay)
        if server.fail_first and server.hits <= server.fail_first:
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"message": "rate limited"}}).encode())
            return
        if server.status != 200:
            self.send_response(server.status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            payload = {"error": {"message": f"rejected {self.headers.get('Authorization', '')}"}}
            self.wfile.write(json.dumps(payload).encode())
            return
        content = server.content
        payload = {
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": server.prompt_tokens, "completion_tokens": server.completion_tokens},
        }
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())


@pytest.fixture()
def server():
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    httpd.hits = 0
    httpd.requests = []
    httpd.content = "[]"
    httpd.status = 200
    httpd.fail_first = 0
    httpd.delay = 0.0
    httpd.prompt_tokens = 100
    httpd.completion_tokens = 50
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _client(server, **kwargs):
    base_url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    defaults = dict(
        provider="adaption",
        model="deepseek-v4-flash",
        api_key=TEST_KEY,
        base_url=base_url,
        max_retries=2,
        base_delay=0.0,
        max_delay=0.0,
        sleep=lambda _s: None,
    )
    defaults.update(kwargs)
    return LLMClient(**defaults)


# --------------------------------------------------------------------------- #
# Mock (unchanged behaviour)


def test_instantiation_mock():
    c = LLMClient()
    assert c.is_mock is True
    assert c.provider == "mock"


def test_mock_classmethod():
    assert LLMClient.mock(seed=7).seed == 7
    assert mock_client(seed=1).is_mock is True
    assert MockLLMClient is LLMClient


def test_determinism_same_prompt():
    c1 = LLMClient(provider="mock", seed=42)
    c2 = LLMClient(provider="mock", seed=42)
    assert c1.complete("hello") == c2.complete("hello")


def test_complete_returns_valid_json():
    c = LLMClient(provider="mock", seed=1)
    data = json.loads(c.complete("test prompt"))
    assert isinstance(data, list) and 2 <= len(data) <= 4
    for t in data:
        for f in ("id", "title", "category", "asset", "prerequisites", "capability_level", "in_scope", "sl5_controls"):
            assert f in t


def test_mock_output_is_marked_as_mock():
    for t in json.loads(LLMClient(provider="mock", seed=1).complete("x")):
        assert t["mock"] is True


def test_mock_invents_no_control_codes():
    for t in json.loads(LLMClient(provider="mock", seed=3).complete("x")):
        assert t["sl5_controls"] == []


def test_mock_does_not_imitate_rand_categories():
    for t in json.loads(LLMClient(provider="mock", seed=5).complete("x")):
        assert t["category"] not in RAND_CATEGORIES


def test_responses_dict():
    c = LLMClient(provider="mock", seed=3, responses={"foo": "BAR-RESPONSE"})
    assert c.complete("please foo now") == "BAR-RESPONSE"


def test_chat():
    c = LLMClient(provider="mock", seed=2)
    assert isinstance(json.loads(c.chat([{"role": "user", "content": "hi"}])), list)


# --------------------------------------------------------------------------- #
# Credentials and redaction


def test_adaption_without_key_fails_closed(monkeypatch):
    monkeypatch.delenv(ADAPTION_ENV_KEY, raising=False)
    c = LLMClient(provider="adaption", base_url="http://127.0.0.1:9/v1")
    with pytest.raises(MissingCredentialError) as excinfo:
        c.complete("hi")
    assert ADAPTION_ENV_KEY in str(excinfo.value)
    assert "refusing to fall back to mock" in str(excinfo.value)


def test_nonmock_without_key_raises():
    c = LLMClient(provider="openai")
    with pytest.raises((ImportError, RuntimeError)):
        c.complete("hi")


def test_provider_error_never_contains_the_key(server):
    server.status = 401
    c = _client(server)
    with pytest.raises(ProviderError) as excinfo:
        c.complete("hi")
    assert TEST_KEY not in str(excinfo.value)
    assert "***" in str(excinfo.value)
    assert TEST_KEY not in json.dumps(c.log)


def test_local_provider_rejects_non_http_endpoint():
    c = LLMClient(provider="local", base_url="file:///tmp/model", model="local")
    with pytest.raises(ProviderError) as excinfo:
        c.complete("hi")
    assert "http" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# Parsing


@pytest.mark.parametrize(
    "text",
    [
        '{"a": 1}',
        '```json\n{"a": 1}\n```',
        'Here is the verdict you asked for:\n```\n{"a": 1}\n```\nHope it helps.',
        'Sure! {"a": 1}',
        '{"a": 1,}',
    ],
)
def test_extract_json_survives_noise(text):
    assert extract_json(text, expect="object") == {"a": 1}


def test_extract_json_rejects_wrong_shape():
    with pytest.raises(SchemaValidationError):
        extract_json('{"a": 1}', expect="array")


def test_complete_repairs_fenced_json(server):
    server.content = '```json\n[{"id": "T1"}]\n```'
    c = _client(server)
    assert c.complete_json("give me json", expect="array") == [{"id": "T1"}]
    assert server.hits == 1


def test_complete_retries_after_garbage_but_retry_is_a_new_request(server):
    server.content = "I am afraid I cannot do that."
    c = _client(server)
    with pytest.raises(SchemaValidationError):
        c.complete_json("give me json", expect="array", retries=1)
    assert server.hits == 2


# --------------------------------------------------------------------------- #
# Retry / backoff


def test_transient_429_is_retried(server):
    server.fail_first = 1
    server.content = '{"ok": true}'
    c = _client(server)
    assert c.complete("hi") == '{"ok": true}'
    assert server.hits == 2


def test_permanent_error_is_not_retried(server):
    server.status = 400
    c = _client(server)
    with pytest.raises(ProviderError):
        c.complete("hi")
    assert server.hits == 1


# --------------------------------------------------------------------------- #
# Cache


def test_cache_hit_skips_the_second_call(server, tmp_path):
    server.content = '{"ok": true}'
    c = _client(server, cache_dir=tmp_path / "cache")
    assert c.complete("same prompt") == '{"ok": true}'
    assert c.complete("same prompt") == '{"ok": true}'
    assert server.hits == 1
    assert c.last_usage["cached"] is True


def test_cache_is_concurrent_safe(server, tmp_path):
    server.content = '{"ok": true}'
    server.delay = 0.2
    c = _client(server, cache_dir=tmp_path / "cache")
    results = []

    def worker():
        results.append(c.complete("shared prompt"))

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert results == ['{"ok": true}'] * 4
    assert server.hits == 1
    files = list((tmp_path / "cache").glob("*.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text())["text"] == '{"ok": true}'


def test_cache_key_changes_with_temperature(tmp_path, server):
    c = _client(server, cache_dir=tmp_path / "cache")
    c.complete("p", temperature=0.0)
    c.complete("p", temperature=0.9)
    assert server.hits == 2


# --------------------------------------------------------------------------- #
# Usage and budget


def test_usage_is_recorded_from_the_provider(server):
    c = _client(server)
    c.complete("hi")
    assert c.last_usage["prompt_tokens"] == 100
    assert c.last_usage["completion_tokens"] == 50
    assert c.last_usage["total_tokens"] == 150


def test_budget_blocks_after_max_usd(server):
    guard = BudgetGuard(max_usd=0.00001, price_input_per_million=1.0, price_output_per_million=1.0)
    c = _client(server, budget=guard)
    with pytest.raises(BudgetExceededError):
        c.complete("hi")
    assert guard.total_tokens >= 150
    with pytest.raises(BudgetExceededError):
        c.complete("another")


def test_budget_raises_when_max_tokens_is_exceeded(server):
    guard = BudgetGuard(max_tokens=10)
    c = _client(server, budget=guard)
    with pytest.raises(BudgetExceededError):
        c.complete("hi")


def test_cost_is_null_without_prices(server):
    c = _client(server)
    c.complete("hi")
    assert c.last_usage["estimated_usd"] is None


def test_cost_uses_supplied_prices(server):
    c = _client(server, prices={"input_per_million": 2.0, "output_per_million": 4.0})
    c.complete("hi")
    assert c.last_usage["estimated_usd"] == pytest.approx(100 * 2 / 1e6 + 50 * 4 / 1e6)
    assert c.budget.snapshot()["estimated_usd"] == pytest.approx(c.last_usage["estimated_usd"])


# --------------------------------------------------------------------------- #
# Empty / truncated responses must never be cached (D1, point 1a)

def test_empty_response_not_cached(server, tmp_path):
    server.content = ""
    c = _client(server, cache_dir=tmp_path / "cache")
    first = c.complete("hello")
    assert first == ""
    # second call must hit the network again (empty not cached)
    hits_before = server.hits
    second = c.complete("hello")
    assert second == ""
    assert server.hits > hits_before


def test_finish_reason_length_not_cached(server, tmp_path):
    # server returns content but with finish_reason=length

    class _TruncHandler(_Handler):
        def do_POST(self):  # noqa: N802
            srv = self.server
            srv.hits += 1
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            srv.requests.append({"path": self.path, "body": body, "headers": dict(self.headers)})
            payload = {
                "choices": [{"message": {"content": "partial"}, "finish_reason": "length"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

    httpd = HTTPServer(("127.0.0.1", 0), _TruncHandler)
    httpd.hits = 0
    httpd.requests = []
    httpd.content = "partial"
    httpd.status = 200
    httpd.fail_first = 0
    httpd.delay = 0.0
    httpd.prompt_tokens = 10
    httpd.completion_tokens = 5
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{httpd.server_address[1]}/v1"
        c = LLMClient(provider="adaption", model="deepseek-v4-flash", api_key=TEST_KEY,
                      base_url=base_url, max_retries=0, base_delay=0.0, max_delay=0.0,
                      sleep=lambda _s: None, cache_dir=tmp_path / "cache2")
        first = c.complete("hello")
        assert first == "partial"
        hits_before = httpd.hits
        second = c.complete("hello")
        assert second == "partial"
        assert httpd.hits > hits_before
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
