import json
from pathlib import Path

from experiments.run_baseline import main as baseline_main
from experiments.run_pipeline import main as pipeline_main
from experiments.run_ablation import main as ablation_main
from scripts.generate_paper_artifacts import (
    PENDING_RUN,
    generate_paper_artifacts,
    main as artifacts_main,
)


def _populate(tmp_path: Path) -> Path:
    res = tmp_path / "results"
    res.mkdir(parents=True, exist_ok=True)
    assert baseline_main(["--mock", "--no-plots", "--output-dir", str(res)]) == 0
    assert pipeline_main(["--mock", "--no-plots", "--output-dir", str(res)]) == 0
    assert ablation_main(["--mock", "--no-plots", "--output-dir", str(res)]) == 0
    return res


def _reportable_record() -> dict:
    return {
        "method": "full_pipeline",
        "condition": "C6",
        "provider": "adaption",
        "model": "some-model",
        "mock": False,
        "ground_truth_verified": True,
        "metrics": {
            "total_pred": 10,
            "unique_pred": 9,
            "matched": 4,
            "precision": 0.4,
            "recall": 0.25,
            "f1": 0.308,
            "duplicate_rate": 0.1,
            "coverage_curve": [],
            "cost_summary": {"total_tokens": 1000, "total_cost_usd": 0.02},
        },
    }


def test_mock_results_never_become_paper_numbers(tmp_path):
    res = _populate(tmp_path)
    figs = tmp_path / "figs"
    rc = artifacts_main(["--results-dir", str(res), "--output-dir", str(figs)])
    assert rc == 0
    summary = (figs / "summary.md").read_text(encoding="utf-8")
    assert PENDING_RUN in summary
    assert "Reportable runs: 0" in summary
    # no figure: an empty plot would read as a measured flat result
    assert not (figs / "coverage_curve.png").exists()
    for name in ("summary.md", "summary.tex", "results.md", "results.tex"):
        assert (figs / name).exists(), name


def test_verified_run_is_promoted(tmp_path):
    res = tmp_path / "results"
    res.mkdir(parents=True)
    (res / "pipeline_results.json").write_text(
        json.dumps([_reportable_record()]), encoding="utf-8"
    )
    out = generate_paper_artifacts(results_dir=str(res), figures_dir=str(tmp_path / "f"))
    assert out["records"] == 1
    md = (tmp_path / "f" / "summary.md").read_text(encoding="utf-8")
    assert "0.2500" in md
    assert "| planned | condition C6" not in md
    assert PENDING_RUN in md  # C0 and C4 still have no verified run


def test_artifacts_function(tmp_path):
    res = _populate(tmp_path)
    figs = tmp_path / "figs2"
    out = generate_paper_artifacts(results_dir=str(res), figures_dir=str(figs), tables_dir=str(tmp_path / "tabs"))
    assert out["records"] == 0
    assert out["pending"]
    assert out["runlog_hash"] and out["runlog_hash"] != "missing"
    assert (figs / "summary.md").exists()


def test_determinism(tmp_path):
    res = _populate(tmp_path)
    figs1 = tmp_path / "f1"
    figs2 = tmp_path / "f2"
    assert artifacts_main(["--results-dir", str(res), "--output-dir", str(figs1)]) == 0
    assert artifacts_main(["--results-dir", str(res), "--output-dir", str(figs2)]) == 0
    for name in ("summary.md", "summary.tex", "results.md", "results.tex"):
        assert (figs1 / name).read_bytes() == (figs2 / name).read_bytes(), name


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
    summary = (figs / "summary.md").read_text(encoding="utf-8")
    assert PENDING_RUN in summary
    assert not (figs / "coverage_curve.png").exists()
