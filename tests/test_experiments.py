import json
from pathlib import Path

from experiments.common import (
    evaluate,
    load_ground_truth,
    load_system_description,
    make_client,
    normalize_predictions,
    plot_coverage_curve,
    save_csv,
    save_json,
)
from experiments.run_baseline import main as baseline_main
from experiments.run_pipeline import main as pipeline_main
from experiments.run_ablation import main as ablation_main


def test_load_helpers():
    gt = load_ground_truth()
    assert len(gt) == 38
    sd = load_system_description()
    assert "Notional" in sd or "notional" in sd.lower()


def test_normalize_and_evaluate(tmp_path):
    client = make_client(seed=1)
    from src.models.generator import ThreatGenerator

    gen = ThreatGenerator(client, system_description="sys")
    preds = gen.generate(n=2)
    norm = normalize_predictions(preds)
    assert isinstance(norm, list)
    assert len(norm) == 2
    gt = load_ground_truth()
    metrics = evaluate(preds, gt, threshold=0.6)
    for key in ("total_pred", "unique_pred", "matched", "precision", "recall", "f1", "duplicate_rate", "category_recall", "coverage_curve", "cost_summary", "unmatched_pred", "unmatched_truth"):
        assert key in metrics


def test_save_json_csv(tmp_path):
    p = tmp_path / "a.json"
    save_json(p, {"x": 1})
    assert json.loads(p.read_text()) == {"x": 1}
    csvp = tmp_path / "a.csv"
    save_csv(csvp, [{"a": 1, "b": 2}], fieldnames=["a", "b"])
    lines = csvp.read_text().strip().splitlines()
    assert lines[0] == "a,b"
    assert lines[1] == "1,2"


def test_plot_coverage_curve_no_matplotlib_error(tmp_path):
    # Should run with matplotlib installed
    results = [{"method": "m", "metrics": {"coverage_curve": [{"k": 1, "recall": 0.5}]}}]
    out = tmp_path / "c.png"
    plot_coverage_curve(results, out)
    assert out.exists()


def test_baseline_main(tmp_path):
    out = tmp_path / "base"
    rc = baseline_main(["--mock", "--no-plots", "--output-dir", str(out)])
    assert rc == 0
    assert (out / "baseline_results.json").exists()
    assert (out / "baseline_summary.csv").exists()
    data = json.loads((out / "baseline_results.json").read_text())
    assert isinstance(data, list)
    assert len(data) == 3
    for item in data:
        assert "method" in item and "predictions" in item and "metrics" in item


def test_pipeline_main(tmp_path):
    out = tmp_path / "pipe"
    rc = pipeline_main(["--mock", "--no-plots", "--output-dir", str(out)])
    assert rc == 0
    assert (out / "pipeline_results.json").exists()
    assert (out / "pipeline_summary.csv").exists()
    data = json.loads((out / "pipeline_results.json").read_text())
    methods = [d["method"] for d in data]
    assert "full_pipeline" in methods


def test_ablation_main(tmp_path):
    out = tmp_path / "abl"
    rc = ablation_main(["--mock", "--no-plots", "--output-dir", str(out), "--dedup-thresholds", "0.6", "0.8"])
    assert rc == 0
    assert (out / "ablation_results.json").exists()
    assert (out / "ablation_summary.csv").exists()
    data = json.loads((out / "ablation_results.json").read_text())
    methods = [d["method"] for d in data]
    assert "gen_only" in methods
    assert "gen_critic" in methods


def test_ablation_default(tmp_path):
    out = tmp_path / "abl2"
    rc = ablation_main(["--mock", "--no-plots", "--output-dir", str(out)])
    assert rc == 0
    data = json.loads((out / "ablation_results.json").read_text())
    methods = [d["method"] for d in data]
    assert "gen_critic_dedup" in methods
    assert "full_pipeline" in methods
