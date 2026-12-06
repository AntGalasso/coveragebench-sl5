"""The validity runner must fail closed: no key, no cap, no result files."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run(args, out_dir, drop_key=True):
    env = dict(os.environ)
    if drop_key:
        env.pop("ADAPTION_API_KEY", None)
    return subprocess.run(
        [sys.executable, str(ROOT / "tools" / "validity_controls.py"), "--out", str(out_dir), *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_missing_key_refuses_and_writes_nothing(tmp_path):
    proc = _run(["--control", "oracle"], tmp_path / "validity")
    assert proc.returncode == 2
    assert "ADAPTION_API_KEY" in (proc.stdout + proc.stderr)
    assert not (tmp_path / "validity").exists()
    assert "Traceback" not in proc.stderr


def test_refusal_happens_before_any_network_or_output(tmp_path):
    proc = _run(["--control", "all"], tmp_path / "validity")
    assert proc.returncode == 2
    assert "no mock fallback" in proc.stdout.lower() or "not set" in proc.stdout.lower()
    assert list(tmp_path.glob("**/*.json")) == []
