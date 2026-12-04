from src.models.verifier import verify_threat, verify_threats, ThreatVerifier
from src.evaluation.matching import match_predictions


def _valid_threat():
    return {"id": "V1", "title": "t", "category": "C", "asset": "a", "in_scope": True, "sl5_controls": ["X"]}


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


def test_verify_threat_controls_empty():
    t = _valid_threat()
    t["sl5_controls"] = []
    r = verify_threat(t)
    assert r["valid"] is False


def test_verify_threats():
    ts = [_valid_threat(), {"id": "V2", "title": "", "category": "C", "asset": "a", "in_scope": True, "sl5_controls": ["X"]}]
    res = verify_threats(ts)
    assert len(res["valid"]) == 1
    assert len(res["invalid"]) == 1
    assert "V2" in res["errors"]


def test_threat_verifier_class():
    v = ThreatVerifier()
    assert v.verify(_valid_threat())["valid"] is True
    res = v.verify_all([_valid_threat()])
    assert len(res["valid"]) == 1


def test_verify_coverage_optional():
    v = ThreatVerifier()
    preds = [{"id": "V1", "title": "t", "asset": "a", "category": "C"}]
    truth = [{"id": "V1", "title": "t", "asset": "a", "category": "C"}]
    res = v.verify_coverage(preds, truth, threshold=0.6)
    assert "matches" in res
    assert res["matched"] == 1
