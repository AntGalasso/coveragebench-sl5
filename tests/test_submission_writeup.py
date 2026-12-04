from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WP = ROOT / "paper" / "submission_writeup.md"


def test_writeup_exists():
    assert WP.is_file()
    text = WP.read_text(encoding="utf-8")
    assert text.strip()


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
    text = WP.read_text(encoding="utf-8")
    assert text.startswith("# ")
