import json
from pathlib import Path

from src.models.control_mapper import ControlMapper, load_control_map, map_controls

DATA = Path(__file__).resolve().parents[1] / "data" / "rand_vectors" / "rand_38.json"


def test_load_control_map():
    m = load_control_map()
    assert "Running Unauthorized Code" in m
    assert m["Running Unauthorized Code"] == ["SL5-RUC-01", "SL5-RUC-02"]


def test_load_control_map_custom_path():
    m = load_control_map(DATA)
    assert len(m) == 9


def test_controls_for_category():
    cm = ControlMapper()
    assert cm.controls_for_category("Supply Chain Attacks") == ["SL5-SC-01", "SL5-SC-02"]


def test_map_existing_controls():
    cm = ControlMapper()
    t = {"id": "X", "category": "Foo", "sl5_controls": ["C1", "C2"]}
    assert cm.map(t) == ["C1", "C2"]


def test_map_from_category():
    cm = ControlMapper()
    t = {"id": "X", "category": "Human Intelligence"}
    assert cm.map(t) == ["SL5-HUM-01", "SL5-HUM-02"]


def test_map_fallback_unknown():
    cm = ControlMapper()
    t = {"id": "X", "category": "Totally Unknown Category XYZ"}
    # keyword fallback: no match -> []
    assert cm.map(t) == []


def test_map_all():
    cm = ControlMapper()
    ts = [{"id": "A", "category": "AI-Specific Attack Vectors"}, {"id": "B", "category": "X", "sl5_controls": ["Z"]}]
    out = cm.map_all(ts)
    assert len(out) == 2
    assert out[0]["sl5_controls"] == ["SL5-AI-01", "SL5-AI-02"]
    assert out[1]["sl5_controls"] == ["Z"]
    # original unchanged
    assert "sl5_controls" not in ts[0]


def test_map_controls_function_single():
    t = {"id": "A", "category": "Supply Chain Attacks"}
    assert map_controls(t) == ["SL5-SC-01", "SL5-SC-02"]


def test_map_controls_function_list():
    ts = [{"id": "A", "category": "Supply Chain Attacks"}]
    out = map_controls(ts)
    assert isinstance(out, list)
    assert out[0]["sl5_controls"] == ["SL5-SC-01", "SL5-SC-02"]


def test_control_mapper_mapping_override():
    cm = ControlMapper(mapping={"Foo": ["BAR-01"]})
    assert cm.map({"category": "Foo"}) == ["BAR-01"]
    assert cm.controls_for_category("Foo") == ["BAR-01"]


def test_determinism():
    cm1 = ControlMapper()
    cm2 = ControlMapper()
    t = {"id": "X", "category": "Running Unauthorized Code"}
    assert cm1.map(t) == cm2.map(t)
