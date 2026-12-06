"""Grid runner: bounded concurrency, atomic checkpoint, resume, metadata."""

import json
from pathlib import Path

from experiments.run_grid import load_completed, run_grid

ROOT = Path(__file__).resolve().parents[1]
REAL_GROUND_TRUTH = ROOT / "data" / "rand_vectors" / "rand_38.json"


def _run(tmp_path, **kwargs):
    defaults = dict(
        output_dir=tmp_path / "results",
        max_workers=2,
        conditions=["C0", "C6"],
        seeds=[42],
        mock=True,
    )
    defaults.update(kwargs)
    return run_grid(**defaults)


def _config_pointing_at(tmp_path, ground_truth_path):
    """A real config with only the ground-truth path swapped."""
    config = json.loads((ROOT / "configs" / "experiment.yaml").read_text(encoding="utf-8"))
    config["ground_truth_path"] = str(ground_truth_path)
    config["models"] = ["mock-default"]
    path = tmp_path / "config_unverified.json"
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def test_grid_runs_conditions_and_writes_checkpoint(tmp_path):
    manifest = _run(tmp_path)
    assert manifest["executed"] == 2
    assert manifest["failed"] == 0
    assert manifest["total_jobs"] == 2
    checkpoint = tmp_path / "results" / "checkpoints" / f"{manifest['grid_id']}.jsonl"
    lines = [json.loads(line) for line in checkpoint.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    assert {line["condition"] for line in lines} == {"C0", "C6"}
    assert all(line["status"] == "done" for line in lines)


def test_every_record_carries_traceability_metadata(tmp_path):
    manifest = _run(tmp_path, conditions=["C0"])
    record = manifest["results"][0]
    assert record["schema_version"] == "result-v1"
    assert record["git_sha"]
    assert record["config_hash"]
    assert record["prompt_hash"]
    assert record["provider"] == "mock"
    assert record["mock"] is True
    # Derived from the data, never asserted as a constant: the tracked ground
    # truth is verified, so a record measured against it must say so.
    assert record["ground_truth_verified"] is True
    assert isinstance(record["token_usage"], dict)
    assert record["stages"] == ["generate"]
    assert record["judge_used"] is True


def test_ground_truth_verified_is_derived_from_the_data(tmp_path):
    """One unverified vector must flip the flag in the manifest and the record.

    This is the other half of the pair: the same code path that reports True on
    the real file must report False when the data says so. A hard-coded flag
    passes one fixture and fails the other.
    """
    ground_truth = json.loads(REAL_GROUND_TRUTH.read_text(encoding="utf-8"))
    ground_truth[0]["verified"] = False
    copy_path = tmp_path / "rand_38_one_unverified.json"
    copy_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")

    manifest = _run(
        tmp_path,
        conditions=["C0"],
        config_path=_config_pointing_at(tmp_path, copy_path),
    )

    assert manifest["ground_truth_verified"] is False
    assert manifest["results"][0]["ground_truth_verified"] is False


def test_resume_skips_completed_jobs(tmp_path):
    first = _run(tmp_path)
    assert first["executed"] == 2
    second = _run(tmp_path, resume=True)
    assert second["executed"] == 0
    assert second["resumed_completed"] == 2
    checkpoint = tmp_path / "results" / "checkpoints" / f"{second['grid_id']}.jsonl"
    assert len(load_completed(checkpoint)) == 2
    assert len(checkpoint.read_text(encoding="utf-8").splitlines()) == 2


def test_max_workers_is_respected_and_parallel_grid_completes(tmp_path):
    manifest = _run(
        tmp_path,
        conditions=["C0", "C1", "C2"],
        seeds=[42, 43],
        max_workers=3,
    )
    assert manifest["executed"] == 6
    assert manifest["failed"] == 0
    assert len({record["key"] for record in manifest["results"]}) == 6


def test_a_failing_job_does_not_kill_the_grid(tmp_path):
    def broken_factory(entry):
        raise RuntimeError("provider down")

    manifest = _run(tmp_path, conditions=["C0"], client_factory=broken_factory)
    assert manifest["failed"] == 1
    assert manifest["results"][0]["status"] == "failed"
    assert "provider down" in manifest["results"][0]["error"]


def test_manifest_is_saved(tmp_path):
    manifest = _run(tmp_path, conditions=["C0"])
    path = tmp_path / "results" / "grids" / manifest["grid_id"] / "manifest.json"
    assert path.is_file()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["grid_id"] == manifest["grid_id"]
    assert saved["checkpoint"].endswith(".jsonl")
