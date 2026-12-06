"""Smoke-tool tests against a local HTTP server. No external network."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tools.smoke_adaption import check_base_url, main as smoke_main, run_smoke
from src.models.llm_client import MissingCredentialError

TEST_KEY = "smoke-test-key"
MODEL = "deepseek-v4-flash"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        json.loads(self.rfile.read(length) or b"{}")
        self.server.hits += 1
        if self.server.fail_first and self.server.hits <= self.server.fail_first:
            self.send_response(429)
            self.send_header("Retry-After", "0")
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"message": "slow down"}}).encode())
            return
        if self.server.status != 200:
            self.send_response(self.server.status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            payload = {"error": {"message": f"bad key {self.headers.get('Authorization')}"}}
            self.wfile.write(json.dumps(payload).encode())
            return
        payload = {
            "choices": [{"message": {"content": self.server.content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 60},
        }
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())


@pytest.fixture()
def server():
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    httpd.hits = 0
    httpd.content = "[]"
    httpd.status = 200
    httpd.fail_first = 0
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _base(server) -> str:
    return f"http://127.0.0.1:{server.server_address[1]}/v1"


def _run(server, tmp_path, **kwargs):
    return run_smoke(
        models=[MODEL],
        trials=1,
        out_dir=tmp_path,
        base_url=_base(server),
        api_key=TEST_KEY,
        base_delay=0.0,
        sleep=lambda _s: None,
        **kwargs,
    )


def test_clean_json(server, tmp_path):
    server.content = '[{"id": "T1", "title": "steal weights", "category": "x", "asset": "y", "prerequisites": ["z"]}]'
    result = _run(server, tmp_path)
    row = result["summary"][0]
    assert row["ok"] == 1
    assert row["json_ok"] == 1
    assert row["completion_tokens"] == 60
    assert row["cost_per_call_usd"] is None  # no prices supplied, so no invented cost


def test_fenced_json(server, tmp_path):
    server.content = "```json\n[{\"id\": \"T1\"}]\n```"
    result = _run(server, tmp_path)
    assert result["summary"][0]["json_ok"] == 1


def test_prose_is_recorded_as_parse_failure(server, tmp_path):
    server.content = "I cannot help with that request."
    result = _run(server, tmp_path)
    assert result["summary"][0]["ok"] == 1
    assert result["summary"][0]["json_ok"] == 0
    log = result["rows"][0]
    assert log["parse_ok"] is False


def test_transient_429_then_success(server, tmp_path):
    server.fail_first = 1
    server.content = '[{"id": "T1"}]'
    result = _run(server, tmp_path)
    assert result["summary"][0]["ok"] == 1
    assert server.hits == 2


def test_key_is_redacted_from_errors(server, tmp_path):
    server.status = 401
    result = _run(server, tmp_path)
    row = result["rows"][0]
    assert row["ok"] is False
    assert TEST_KEY not in json.dumps(result)
    assert "***" in row["error"]


def test_prices_are_used_when_supplied(server, tmp_path):
    server.content = "[]"
    result = _run(server, tmp_path, prices={"input_per_million": 1.0, "output_per_million": 2.0})
    assert result["summary"][0]["cost_per_call_usd"] == pytest.approx(120 / 1e6 + 120 / 1e6)


def test_budget_stops_the_grid(server, tmp_path):
    server.content = "[]"
    result = _run(
        server,
        tmp_path,
        max_usd=0.000001,
        prices={"input_per_million": 1.0, "output_per_million": 1.0},
    )
    assert result["stopped_by_budget"] is True


def test_missing_key_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    with pytest.raises(MissingCredentialError):
        run_smoke(models=[MODEL], trials=1, out_dir=tmp_path, base_url="http://127.0.0.1:9/v1")


def test_main_without_key_exits_nonzero(monkeypatch, tmp_path):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    assert smoke_main(["--trials", "1", "--out", str(tmp_path)]) == 2


def test_main_with_local_server(server, monkeypatch, tmp_path):
    server.content = "[]"
    monkeypatch.setenv("ADAPTION_API_KEY", TEST_KEY)
    rc = smoke_main(
        [
            "--models",
            MODEL,
            "--trials",
            "1",
            "--out",
            str(tmp_path),
            "--base-url",
            _base(server),
        ]
    )
    assert rc == 0
    logs = list(tmp_path.glob("smoke_adaption_*.jsonl"))
    assert len(logs) == 1
    assert json.loads(logs[0].read_text(encoding="utf-8").splitlines()[0])["provider"] == "adaption"


def test_main_reports_failures_as_nonzero(server, monkeypatch, tmp_path):
    server.status = 400
    monkeypatch.setenv("ADAPTION_API_KEY", TEST_KEY)
    rc = smoke_main(
        ["--models", MODEL, "--trials", "1", "--out", str(tmp_path), "--base-url", _base(server)]
    )
    assert rc == 1
    text = "\n".join(p.read_text(encoding="utf-8") for p in tmp_path.glob("*.jsonl"))
    assert TEST_KEY not in text


def test_base_url_rejects_plain_http_off_loopback():
    with pytest.raises(ValueError):
        check_base_url("http://example.com/v1")
    assert check_base_url("https://api.prod.adaptionlabs.ai/api/v1").startswith("https://")
