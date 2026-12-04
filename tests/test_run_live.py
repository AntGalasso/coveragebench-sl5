import json
import os
from pathlib import Path

from experiments.run_live import main as run_live_main, run_live


def test_mock_fallback_exit_and_outputs(tmp_path):
    out = tmp_path / "out"
    assert run_live_main(["--mock", "--no-plots", "--output-dir", str(out)]) == 0
    assert (out / "pipeline_results.json").exists()
    assert (out / "pipeline_summary.csv").exists()
    assert (out / "live_results.json").exists()
    assert (out / "live_summary.csv").exists()


def test_no_keys_fallback_openai(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = tmp_path / "out"
    assert run_live_main(["--provider", "openai", "--no-plots", "--output-dir", str(out)]) == 0
    assert (out / "pipeline_results.json").exists()
    assert (out / "live_results.json").exists()


def test_no_keys_fallback_anthropic(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = tmp_path / "out"
    assert run_live_main(["--provider", "anthropic", "--no-plots", "--output-dir", str(out)]) == 0
    assert (out / "pipeline_results.json").exists()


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


def test_run_live_function(tmp_path):
    out = tmp_path / "fn"
    res = run_live(provider="mock", seed=1, output_dir=str(out), no_plots=True)
    assert isinstance(res, list)
    assert (out / "live_results.json").exists()
