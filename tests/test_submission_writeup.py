"""The paper may not contain a numeric metric that no verified run backs."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WP = ROOT / "paper" / "submission_writeup.md"

# "recall = 0.42", "precision: 61%", "F1 of 0.5", "coverage is 0.3" ...
METRIC_CLAIM = re.compile(
    r"(?i)\b(recall|precision|f1|coverage|duplicate[_ ]rate)\b"
    r"\s*(?:=|:|\bis\b|\bof\b|\bwas\b|\bdi\b)\s*"
    r"[-+]?\d+(?:\.\d+)?\s*%?"
)


def test_writeup_exists():
    assert WP.is_file()
    assert WP.read_text(encoding="utf-8").strip()


def test_writeup_sections():
    text = WP.read_text(encoding="utf-8")
    for heading in (
        "Abstract",
        "Research Gap",
        "Hypotheses (H1-H3)",
        "Ground Truth: RAND-38 & SL5",
        "Method: Multi-Agent Pipeline",
        "Results and Ablations",
        "Limitations",
        "Infohazard Safety",
    ):
        assert f"## {heading}" in text, heading


def test_writeup_keywords():
    text = WP.read_text(encoding="utf-8").lower()
    for kw in ("rand-38", "sl5", "notional", "infohazard"):
        assert kw in text, kw


def test_title_present():
    assert WP.read_text(encoding="utf-8").startswith("# ")


def test_no_unmeasured_numeric_metric():
    text = WP.read_text(encoding="utf-8")
    matches = [m.group(0) for m in METRIC_CLAIM.finditer(text)]
    assert not matches, (
        "the paper states numeric metrics that no verified run backs: "
        f"{matches}. Generate tables from results/ and cite them instead."
    )


def test_results_are_marked_pending():
    text = WP.read_text(encoding="utf-8")
    assert "PENDING_RUN" in text
    assert "No verified measurement exists yet" in text


def test_hypotheses_are_not_claimed_as_supported():
    text = WP.read_text(encoding="utf-8").lower()
    for phrase in ("h1 is supported", "h2 is supported", "h3 is supported"):
        assert phrase not in text
