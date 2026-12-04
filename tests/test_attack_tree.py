import json
from pathlib import Path

from src.core.attack_tree import AttackTree, AttackTreeNode
from src.core.threat_graph import normalize_threat

DATA = Path(__file__).resolve().parents[1] / "data" / "rand_vectors" / "rand_38.json"


def test_from_threats_structure():
    data = json.loads(DATA.read_text())
    tree = AttackTree.from_threats(data)
    assert tree.root.label == "Compromise model weights"
    # 9 categories
    assert len(tree.root.children) == 9
    # leaves = 38
    assert len(tree.leaves()) == 38
    # all leaves are threats
    assert all(n.is_leaf for n in tree.leaves())


def test_paths():
    data = json.loads(DATA.read_text())
    tree = AttackTree.from_threats(data)
    paths = tree.paths()
    assert len(paths) == 38
    for p in paths:
        assert p[0] == "Compromise model weights"
        assert len(p) == 3


def test_depth_and_size():
    data = json.loads(DATA.read_text())
    tree = AttackTree.from_threats(data)
    assert tree.depth() == 3
    # root + 9 categories + 38 leaves
    assert tree.size() == 1 + 9 + 38


def test_custom_root_label():
    data = [{"id": "V001", "title": "t", "category": "C"}]
    tree = AttackTree.from_threats(data, root_label="RootX")
    assert tree.root.label == "RootX"
    assert len(tree.leaves()) == 1


def test_empty_threats():
    tree = AttackTree.from_threats([])
    assert tree.root.children == []
    assert tree.leaves() == []
    assert tree.depth() == 1
    assert tree.size() == 1
    assert tree.paths() == [[tree.root.label]]
