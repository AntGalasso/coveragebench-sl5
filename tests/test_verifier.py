"""The verifier checks prerequisites and internal consistency — never validity (§5.3)."""

from src.models.verifier import verify_threat, verify_threats, ThreatVerifier


def _valid_threat():
    return {
        "id": "V1",
        "title": "t",
        "category": "C",
        "asset": "a",
        "prerequisites": ["network access"],
        "in_scope": True,
        "sl5_controls": [],
    }


def test_verify_threat_valid():
    r = verify_threat(_valid_threat())
    assert r["valid"] is True
    assert r["errors"] == []


def test_verify_threat_missing_field():
    t = _valid_threat()
    del t["title"]
    r = verify_threat(t)
    assert r["valid"] is False
    assert any("title" in e for e in r["errors"])


def test_verify_threat_empty_value():
    t = _valid_threat()
    t["id"] = "   "
    r = verify_threat(t)
    assert r["valid"] is False


def test_verify_threat_in_scope_not_bool():
    t = _valid_threat()
    t["in_scope"] = 1
    r = verify_threat(t)
    assert r["valid"] is False


def test_missing_controls_is_not_an_error():
    """Real SL5 control identifiers are not in this repo; requiring one forced invention."""
    t = _valid_threat()
    t["sl5_controls"] = []
    assert verify_threat(t)["valid"] is True
    t2 = _valid_threat()
    del t2["sl5_controls"]
    assert verify_threat(t2)["valid"] is True


def test_empty_controls_entries_are_an_error():
    t = _valid_threat()
    t["sl5_controls"] = ["  "]
    r = verify_threat(t)
    assert r["valid"] is False


def test_missing_prerequisites_is_an_error():
    t = _valid_threat()
    t["prerequisites"] = []
    r = verify_threat(t)
    assert r["valid"] is False
    assert any("prerequisites" in e for e in r["errors"])

    t2 = _valid_threat()
    del t2["prerequisites"]
    assert verify_threat(t2)["valid"] is False


def test_verify_threats():
    bad = _valid_threat()
    bad["title"] = ""
    bad["id"] = "V2"
    res = verify_threats([_valid_threat(), bad])
    assert len(res["valid"]) == 1
    assert len(res["invalid"]) == 1
    assert "V2" in res["errors"]


def test_threat_verifier_class():
    v = ThreatVerifier()
    assert v.verify(_valid_threat())["valid"] is True
    res = v.verify_all([_valid_threat()])
    assert len(res["valid"]) == 1


def test_verify_coverage_uses_judge():
    v = ThreatVerifier()
    preds = [{"id": "V1", "title": "t", "asset": "a", "category": "C"}]
    truth = [{"id": "V1", "title": "t", "asset": "a", "category": "C"}]

    def judge(predictions, ground_truth):
        return {0: [0]}

    res = v.verify_coverage(preds, truth, judge=judge)
    assert "matches" in res
    assert res["matched"] == 1


def test_verify_coverage_without_judge_matches_nothing():
    v = ThreatVerifier()
    preds = [{"id": "V1", "title": "t", "asset": "a", "category": "C"}]
    truth = [{"id": "V1", "title": "t", "asset": "a", "category": "C"}]
    res = v.verify_coverage(preds, truth)
    assert res["matched"] == 0
    assert res["recall"] == 0.0
