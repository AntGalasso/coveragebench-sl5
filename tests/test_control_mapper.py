"""The control mapper must not invent SL5 identifiers (knowledge.md §4)."""

import json

from src.models.control_mapper import ControlMapper, load_control_map, map_controls


def test_no_invented_taxonomy_by_default():
    cm = ControlMapper()
    assert cm.controls_for_category("Supply Chain Attacks") == []
    assert cm.controls_for_category("Human Intelligence") == []


def test_map_preserves_existing_controls():
    cm = ControlMapper()
    t = {"id": "X", "category": "Foo", "sl5_controls": ["C1", "C2"]}
    assert cm.map(t) == ["C1", "C2"]


def test_map_returns_empty_without_controls():
    cm = ControlMapper()
    assert cm.map({"id": "A", "category": "Supply Chain Attacks"}) == []


def test_map_all_sets_empty_list_and_does_not_mutate_input():
    cm = ControlMapper()
    src = [{"id": "A", "category": "AI-Specific Attack Vectors"}]
    out = cm.map_all(src)
    assert out[0]["sl5_controls"] == []
    assert "sl5_controls" not in src[0]


def test_map_controls_helper():
    assert map_controls({"id": "A", "category": "Supply Chain Attacks"}) == []
    assert map_controls([{"id": "A", "category": "Supply Chain Attacks"}])[0]["sl5_controls"] == []


def test_control_map_only_uses_identifiers_present_in_the_file(tmp_path):
    path = tmp_path / "vectors.json"
    path.write_text(
        json.dumps(
            [
                {"id": "A", "category": "Cat A", "sl5_controls": ["SUP-1"]},
                {"id": "B", "category": "Cat B", "sl5_controls": []},
            ]
        ),
        encoding="utf-8",
    )
    mapping = load_control_map(path)
    assert mapping.get("Cat A") == ["SUP-1"]
    assert mapping.get("Cat B") == []


def test_control_map_missing_file_is_empty(tmp_path):
    assert load_control_map(tmp_path / "nope.json") == {}
