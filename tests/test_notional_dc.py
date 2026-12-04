from pathlib import Path

DC_PATH = Path(__file__).resolve().parents[1] / "data" / "system_description" / "notional_dc.md"

REQUIRED_SECTIONS = ["Asset", "Trust boundaries", "Flussi dati", "Profilo attaccante nation-state"]


def test_file_exists():
    assert DC_PATH.is_file()


def test_sections_present():
    content = DC_PATH.read_text(encoding="utf-8")
    lowered = content.lower()
    for section in REQUIRED_SECTIONS:
        assert section.lower() in lowered, f"missing section: {section}"


def test_notional_language():
    content = DC_PATH.read_text(encoding="utf-8").lower()
    assert "notional" in content
    assert "abstract" in content
