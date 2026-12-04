import json
from pathlib import Path

import pytest

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "rand_vectors" / "rand_38.json"

EXPECTED_CATEGORIES = {
    "Running Unauthorized Code",
    "Compromising Existing Credentials",
    "Undermining the Access Control System Itself",
    "Bypassing Primary Security System Altogether",
    "Nontrivial Access to Data or Networks",
    "Unauthorized Physical Access to Systems",
    "Supply Chain Attacks",
    "Human Intelligence",
    "AI-Specific Attack Vectors",
}

REQUIRED_FIELDS = {
    "id", "category", "title", "asset", "prerequisites",
    "capability_level", "in_scope", "description", "page",
    "capability", "provenance", "sl5_controls",
}

ALLOWED_CAPABILITIES = {"OC1", "OC2", "OC3", "OC4", "OC5"}

ALLOWED_LEVELS = {"nation-state", "insider", "criminal", "script-kiddie"}


@pytest.fixture(scope="module")
def vectors():
    with DATA_PATH.open(encoding="utf-8") as f:
        data = json.load(f)
    assert isinstance(data, list)
    return data


def test_count(vectors):
    assert len(vectors) == 38


def test_ids_unique_and_format(vectors):
    ids = [v["id"] for v in vectors]
    assert len(ids) == len(set(ids))
    assert sorted(ids) == [f"V{i:03d}" for i in range(1, 39)]


def test_required_fields(vectors):
    for v in vectors:
        assert REQUIRED_FIELDS.issubset(v.keys())
        assert isinstance(v["id"], str) and v["id"]
        assert isinstance(v["category"], str) and v["category"]
        assert isinstance(v["title"], str) and v["title"].strip()
        assert isinstance(v["asset"], str) and v["asset"].strip()
        assert isinstance(v["prerequisites"], list)
        assert all(isinstance(x, str) for x in v["prerequisites"])
        assert v["capability_level"] in ALLOWED_LEVELS
        assert isinstance(v["in_scope"], bool)
        assert isinstance(v["sl5_controls"], list)
        assert all(isinstance(x, str) and x for x in v["sl5_controls"])
        assert isinstance(v["description"], str) and v["description"].strip()
        assert isinstance(v["page"], int) and not isinstance(v["page"], bool)
        assert isinstance(v["capability"], list) and v["capability"]
        assert all(isinstance(x, str) and x in ALLOWED_CAPABILITIES for x in v["capability"])
        assert isinstance(v["provenance"], str) and v["provenance"].strip()


def test_categories(vectors):
    cats = {v["category"] for v in vectors}
    assert cats == EXPECTED_CATEGORIES
    assert len(cats) == 9
    for cat in EXPECTED_CATEGORIES:
        assert any(v["category"] == cat for v in vectors)


def test_in_scope_count(vectors):
    assert sum(1 for v in vectors if v["in_scope"]) >= 30
