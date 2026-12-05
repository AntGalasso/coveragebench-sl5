"""A live run must fail without credentials; only an explicit --mock may produce mock output."""

import json

import pytest

from experiments.run_live import (
    MissingCredentialError,
    _resolve_provider,
    main as run_live_main,
    run_live,
)


def _clear_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_explicit_mock_runs(tmp_path):
    out = tmp_path / "out"
    assert run_live_main(["--mock", "--no-plots", "--output-dir", str(out)]) == 0
    for name in ("pipeline_results.json", "pipeline_summary.csv", "live_results.json", "live_summary.csv"):
        assert (out / name).exists(), name


@pytest.mark.parametrize("provider,env_key", [("openai", "OPENAI_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")])
def test_missing_key_exits_nonzero_and_writes_nothing(tmp_path, monkeypatch, provider, env_key):
    _clear_keys(monkeypatch)
    out = tmp_path / "out"
    assert run_live_main(["--provider", provider, "--no-plots", "--output-dir", str(out)]) == 1
    assert not (out / "pipeline_results.json").exists()
    assert not (out / "live_results.json").exists()


@pytest.mark.parametrize("provider,env_key", [("openai", "OPENAI_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")])
def test_resolve_provider_never_downgrades_to_mock(monkeypatch, provider, env_key):
    _clear_keys(monkeypatch)
    with pytest.raises(MissingCredentialError) as excinfo:
        _resolve_provider(provider)
    assert env_key in str(excinfo.value)
    assert "refusing to fall back to mock" in str(excinfo.value)


def test_resolve_provider_accepts_key(monkeypatch):
    _clear_keys(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    assert _resolve_provider("openai") == "openai"


def test_run_live_function_explicit_mock(tmp_path):
    out = tmp_path / "fn"
    res = run_live(provider="mock", seed=1, output_dir=str(out), no_plots=True)
    assert isinstance(res, list)
    assert (out / "live_results.json").exists()


def test_determinism(tmp_path):
    out1 = tmp_path / "a"
    out2 = tmp_path / "b"
    assert run_live_main(["--mock", "--no-plots", "--seed", "7", "--output-dir", str(out1)]) == 0
    assert run_live_main(["--mock", "--no-plots", "--seed", "7", "--output-dir", str(out2)]) == 0
    a = json.loads((out1 / "pipeline_results.json").read_text())
    b = json.loads((out2 / "pipeline_results.json").read_text())
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    la = json.loads((out1 / "live_results.json").read_text())
    lb = json.loads((out2 / "live_results.json").read_text())
    assert json.dumps(la, sort_keys=True) == json.dumps(lb, sort_keys=True)
