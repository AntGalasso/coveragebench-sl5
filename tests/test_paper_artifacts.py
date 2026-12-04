import json
import os
from pathlib import Path

from experiments.run_baseline import main as baseline_main
from experiments.run_pipeline import main as pipeline_main
from experiments.run_ablation import main as ablation_main
from scripts.generate_paper_artifacts import main as artifacts_main, generate_paper_artifacts


def _populate(tmp_path: Path) -> Path:
    res = tmp_path / "results"
    res.mkdir(parents=True, exist_ok=True)
    assert baseline_main(["--mock", "--no-plots", "--output-dir", str(res)]) == 0
    assert pipeline_main(["--mock", "--no-plots", "--output-dir", str(res)]) == 0
    assert ablation_main(["--mock", "--no-plots", "--output-dir", str(res)]) == 0
    return res


def test_artifacts_main_exit_and_figures(tmp_path):
    res = _populate(tmp_path)
    figs = tmp_path / "figs"
    rc = artifacts_main(["--results-dir", str(res), "--output-dir", str(figs)])
    assert rc == 0
    for name in ("coverage_curve.png", "category_recall.png", "precision_recall.png"):
        assert (figs / name).exists(), name
    for name in ("summary.md", "summary.tex", "results.md", "results.tex"):
        assert (figs / name).exists(), name


def test_artifacts_function(tmp_path):
    res = _populate(tmp_path)
    figs = tmp_path / "figs2"
    out = generate_paper_artifacts(results_dir=str(res), figures_dir=str(figs), tables_dir=str(tmp_path / "tabs"))
    assert out["records"] >= 3
    assert (figs / "coverage_curve.png").exists()


def test_determinism(tmp_path):
    res = _populate(tmp_path)
    figs1 = tmp_path / "f1"
    figs2 = tmp_path / "f2"
    assert artifacts_main(["--results-dir", str(res), "--output-dir", str(figs1)]) == 0
    assert artifacts_main(["--results-dir", str(res), "--output-dir", str(figs2)]) == 0
    for name in ("coverage_curve.png", "category_recall.png", "precision_recall.png", "summary.md", "summary.tex", "results.md", "results.tex"):
        a = (figs1 / name).read_bytes()
        b = (figs2 / name).read_bytes()
        assert a == b, name


def test_no_plots(tmp_path):
    res = _populate(tmp_path)
    figs = tmp_path / "fnp"
    rc = artifacts_main(["--results-dir", str(res), "--output-dir", str(figs), "--no-plots"])
    assert rc == 0
    assert not (figs / "coverage_curve.png").exists()
    assert (figs / "summary.md").exists()


def test_no_network_and_empty(tmp_path):
    res = tmp_path / "empty"
    res.mkdir()
    figs = tmp_path / "fempty"
    rc = artifacts_main(["--results-dir", str(res), "--output-dir", str(figs)])
    assert rc == 0
    assert (figs / "coverage_curve.png").exists()
