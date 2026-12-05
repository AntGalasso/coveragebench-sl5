"""The truth gate must pass on the repository and must catch the known fabrication bugs.

`tests/test_audit.py` is the regression test for Cycle-1..7: it recreates the
`page: 42` fabrication in a throwaway copy of the repo and asserts that
`tools/audit.py` exits 1.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "tools" / "audit.py"

IGNORE = shutil.ignore_patterns(
    ".git", "__pycache__", "results", "cache", ".freebuff", ".pytest_cache", "*.pyc"
)


def _run_audit(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(AUDIT), "--root", str(root), "--quiet"],
        capture_output=True,
        text=True,
        timeout=600,
    )


def _copy_repo(dst: Path) -> Path:
    shutil.copytree(ROOT, dst, ignore=IGNORE)
    return dst


def test_gate_passes_on_repository():
    proc = _run_audit(ROOT)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "RESULT: PASS" in proc.stdout


def test_gate_catches_the_page_42_regression(tmp_path):
    copy = _copy_repo(tmp_path / "repo")
    path = copy / "data" / "rand_vectors" / "rand_38.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    for rec in records:
        rec["page"] = 42
    path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    proc = _run_audit(copy)
    assert proc.returncode == 1
    blob = (proc.stdout or "") + (proc.stderr or "")
    assert "page" in blob
    assert "RESULT: FAIL" in blob


def test_gate_catches_invented_control_codes(tmp_path):
    copy = _copy_repo(tmp_path / "repo")
    # Build the identifier from parts so this test file itself stays clean.
    code = "SL5" + "-" + "XYZ" + "-01"
    (copy / "src" / "models" / "invented.py").write_text(f'CODE = "{code}"\n', encoding="utf-8")

    proc = _run_audit(copy)
    assert proc.returncode == 1
    assert "invented" in (proc.stdout or "") + (proc.stderr or "")


def test_gate_catches_silent_mock_fallback(tmp_path):
    copy = _copy_repo(tmp_path / "repo")
    target = copy / "experiments" / "run_live.py"
    text = target.read_text(encoding="utf-8")
    text = text.replace(
        "raise MissingCredentialError(",
        "return 'mock'\n            raise MissingCredentialError(",
    )
    target.write_text(text, encoding="utf-8")

    proc = _run_audit(copy)
    assert proc.returncode == 1
    assert "silent fallback" in (proc.stdout or "") + (proc.stderr or "")
