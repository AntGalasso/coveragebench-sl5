from src.core.dedup import (
    normalize_text, tokenize, jaccard_similarity, text_similarity,
    deduplicate, duplicate_rate,
)


def test_normalize_text():
    assert normalize_text("  Hello,   World!! ") == "hello world"
    assert normalize_text(None) == ""


def test_tokenize():
    assert tokenize("A B  C") == ["a", "b", "c"]
    assert tokenize("") == []


def test_jaccard():
    assert jaccard_similarity("a b", "a b") == 1.0
    assert jaccard_similarity("a b", "c d") == 0.0
    # partial
    assert abs(jaccard_similarity("a b c", "a b d") - 0.5) < 1e-9


def test_text_similarity_dict():
    a = {"title": "Exploit vuln", "asset": "cluster", "category": "Running Unauthorized Code"}
    b = {"title": "Exploit vuln", "asset": "cluster", "category": "Running Unauthorized Code"}
    assert text_similarity(a, b) == 1.0


def test_deduplicate():
    threats = [
        {"title": "Exploit vuln", "asset": "cluster", "category": "RUC"},
        {"title": "Exploit vuln", "asset": "cluster", "category": "RUC"},
        {"title": "Other thing", "asset": "vpn", "category": "Cred"},
    ]
    kept, groups = deduplicate(threats, threshold=0.8)
    assert len(kept) == 2
    assert sum(len(g) for g in groups) == 1
    # total consistency
    assert len(kept) + sum(len(g) for g in groups) == len(threats)


def test_duplicate_rate():
    assert duplicate_rate(10, 8) == 0.2
    assert duplicate_rate(0, 0) == 0.0
