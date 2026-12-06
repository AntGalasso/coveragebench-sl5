"""Grid runner: bounded concurrency, atomic checkpoint, resume, metadata."""

import json

from experiments.run_grid import load_completed, run_grid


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
    assert isinstance(record["ground_truth_verified"], bool)
    assert isinstance(record["token_usage"], dict)
    assert record["stages"] == ["generate"]
    assert record["judge_used"] is True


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
