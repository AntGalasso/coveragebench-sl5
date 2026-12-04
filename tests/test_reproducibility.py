import json

from experiments.run_baseline import main as baseline_main
from experiments.run_all import main as run_all_main


def test_baseline_deterministic(tmp_path):
    out1 = tmp_path / "r1"
    out2 = tmp_path / "r2"
    assert baseline_main(["--mock", "--no-plots", "--seed", "7", "--output-dir", str(out1)]) == 0
    assert baseline_main(["--mock", "--no-plots", "--seed", "7", "--output-dir", str(out2)]) == 0
    a = json.loads((out1 / "baseline_results.json").read_text())
    b = json.loads((out2 / "baseline_results.json").read_text())
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_run_all_end_to_end(tmp_path):
    out = tmp_path / "all"
    assert run_all_main(["--mock", "--no-plots", "--output-dir", str(out)]) == 0
    assert (out / "run_all_summary.json").exists()
    summary = json.loads((out / "run_all_summary.json").read_text())
    assert summary["exit_status"] == 0
    assert set(summary["runners"]) == {"baseline", "pipeline", "ablation"}
    assert (out / "baseline" / "baseline_results.json").exists()
    assert (out / "pipeline" / "pipeline_results.json").exists()
    assert (out / "ablation" / "ablation_results.json").exists()

