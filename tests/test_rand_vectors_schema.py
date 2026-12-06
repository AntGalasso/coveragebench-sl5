"""Schema tests for data/rand_vectors/rand_38.json.

These tests exist to make the Cycle-1..7 failure impossible to commit again:
a constant `page`, a templated description, a constant capability list, or a
`verified: true` record that no source file can back.

They do NOT weaken when the file is unverified: they assert the honest
representation of ignorance (`null` + `verified: false`) and turn into the full
source-traceability check as soon as the human supplies the RAND text (H1).
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "rand_vectors" / "rand_38.json"
SOURCE_PATH = ROOT / "data" / "source" / "rand_table5_1.txt"
CONTROLS_PATH = ROOT / "data" / "source" / "sl5_controls.txt"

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

# knowledge.md §4 schema. A value may be null; the key may not be missing.
REQUIRED_FIELDS = {
    "id", "category", "title", "description", "asset", "prerequisites",
    "capability", "in_scope", "scope_reason", "page", "source_quote",
    "verified", "provenance",
}

ALLOWED_CAPABILITIES = {"OC1", "OC2", "OC3", "OC4", "OC5"}

# The description template an earlier cycle generated from title + asset.
TEMPLATE_DESCRIPTION = re.compile(r"^adversary attempts? to .+ against the .+\.?$", re.I)
# An invented control identifier; built from parts so this file never contains one.
INVENTED_CONTROL = re.compile(r"\bSL5" + r"-[A-Z]{2,}-\d{1,3}\b")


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
        assert REQUIRED_FIELDS.issubset(v.keys()), f"{v.get('id')}: missing {REQUIRED_FIELDS - set(v)}"
        assert isinstance(v["id"], str) and v["id"]
        assert isinstance(v["category"], str) and v["category"]
        assert isinstance(v["title"], str) and v["title"].strip()
        assert isinstance(v["asset"], str) and v["asset"].strip()
        assert isinstance(v["prerequisites"], list)
        assert all(isinstance(x, str) for x in v["prerequisites"])
        assert isinstance(v["in_scope"], bool)
        assert isinstance(v["verified"], bool)
        assert isinstance(v["provenance"], str) and v["provenance"].strip()
        assert isinstance(v["sl5_controls"], list)
        assert all(isinstance(x, str) and x for x in v["sl5_controls"])
        # A residual hypothesis field that is not in the v5 schema: removed in
        # Cycle 9 because nothing in the repository can back its value.
        assert "capability_level" not in v, f"{v['id']}: residual capability_level"


def test_unverified_records_are_explicitly_unknown(vectors):
    """Rule 1: what we do not know must be null/false, never a plausible value."""
    for v in vectors:
        if v["verified"]:
            continue
        assert v["page"] is None, f"{v['id']}: unverified record carries page={v['page']!r}"
        assert v["source_quote"] is None, f"{v['id']}: unverified record carries a quote"
        assert v["description"] is None, f"{v['id']}: unverified record carries a description"
        assert v["capability"] is None, f"{v['id']}: unverified record carries capability={v['capability']!r}"
        assert v.get("in_scope_verified") is False
        assert v["provenance"].lower().startswith("unverified")


def test_no_constant_placeholder_values(vectors):
    """A value copied onto every record is the shape of a disguised placeholder."""
    for field in ("page", "source_quote", "capability", "description"):
        values = [v[field] for v in vectors if v[field] not in (None, "", [], {})]
        if len(values) > 2:
            distinct = {json.dumps(x, sort_keys=True) for x in values}
            assert len(distinct) > 1, f"{field} is identical on all {len(values)} records"


def test_no_template_descriptions(vectors):
    for v in vectors:
        desc = v["description"]
        if isinstance(desc, str):
            assert not TEMPLATE_DESCRIPTION.match(desc.strip()), f"{v['id']}: template description"


def test_categories(vectors):
    cats = {v["category"] for v in vectors}
    assert cats == EXPECTED_CATEGORIES
    assert len(cats) == 9


def test_in_scope_count(vectors):
    # A sanity bound on the hypothesis set, not a claim about the source.
    assert sum(1 for v in vectors if v["in_scope"]) >= 30


def test_verified_vectors_are_traceable(vectors):
    """When H1 lands, every verified vector must be grep-able in the source."""
    verified = [v for v in vectors if v["verified"]]
    if not verified:
        return  # unverified hypothesis set: nothing to trace yet
    assert SOURCE_PATH.is_file(), "verified vectors require data/source/rand_table5_1.txt"
    raw = SOURCE_PATH.read_text(encoding="utf-8")
    source = " ".join(raw.split()).lower()
    for v in verified:
        quote = v["source_quote"]
        assert isinstance(quote, str) and quote.strip()
        assert 1 <= len(quote.split()) <= 15, f"{v['id']}: source_quote must be <= 15 words"
        assert " ".join(quote.split()).lower() in source, f"{v['id']}: quote not found in source"
        assert isinstance(v["page"], int) and not isinstance(v["page"], bool)
        assert str(v["page"]) in raw, f"{v['id']}: page {v['page']} not greppable in source"
        assert isinstance(v["description"], str) and v["description"].strip()
        if v["capability"] is not None:
            assert isinstance(v["capability"], list) and v["capability"]
            assert all(c in ALLOWED_CAPABILITIES for c in v["capability"])


def test_no_invented_control_codes(vectors):
    """Controls must come from a human-supplied file, never from the model's imagination."""
    for v in vectors:
        for code in v["sl5_controls"]:
            assert not INVENTED_CONTROL.match(code) or CONTROLS_PATH.is_file(), (
                f"{v['id']}: control {code!r} has no supplied control file"
            )
            if CONTROLS_PATH.is_file():
                assert code in CONTROLS_PATH.read_text(encoding="utf-8")
