import json
from pathlib import Path

from src.core.threat_graph import ThreatNode, ThreatGraph, normalize_threat, build_graph

DATA = Path(__file__).resolve().parents[1] / "data" / "rand_vectors" / "rand_38.json"


def test_normalize_threat_defaults():
    node = normalize_threat({})
    assert node.id == "V?"
    assert node.title == ""
    assert node.prerequisites == []
    assert node.sl5_controls == []
    assert node.in_scope is True


def test_normalize_threat_coercion():
    node = normalize_threat({"id": 5, "title": "T", "prerequisites": "p1", "in_scope": 0, "sl5_controls": "c1"})
    assert node.id == "5"
    assert node.prerequisites == ["p1"]
    assert node.in_scope is False
    assert node.sl5_controls == ["c1"]


def test_add_node_and_edges():
    g = ThreatGraph()
    g.add_node({"id": "A", "title": "a", "prerequisites": []})
    g.add_node({"id": "B", "title": "b", "prerequisites": ["A"]})
    g.add_edge("A", "B")
    assert "A" in g.nodes and "B" in g.nodes
    assert g.predecessors("B") == ["A"]
    assert g.successors("A") == ["B"]


def test_build_graph_from_rand_vectors():
    data = json.loads(DATA.read_text())
    g = build_graph(data)
    assert len(g.nodes) == 38
    # topological order includes all nodes
    order = g.topological_order()
    assert len(order) == 38
    assert set(order) == set(g.nodes.keys())
    # edges from prerequisites (none in data, but method works)
    assert isinstance(g.edges, list)


def test_build_graph_with_prereqs():
    threats = [
        {"id": "X", "title": "x", "prerequisites": []},
        {"id": "Y", "title": "y", "prerequisites": ["X"]},
    ]
    g = build_graph(threats)
    assert g.predecessors("Y") == ["X"]
    order = g.topological_order()
    assert order.index("X") < order.index("Y")


def test_topological_cycle_handling():
    g = ThreatGraph()
    g.add_node({"id": "A"})
    g.add_node({"id": "B"})
    g.add_edge("A", "B")
    g.add_edge("B", "A")
    order = g.topological_order()
    assert set(order) == {"A", "B"}


def test_to_dict_roundtrip():
    g = build_graph([{"id": "A", "title": "a"}, {"id": "B", "title": "b", "prerequisites": ["A"]}])
    d = g.to_dict()
    g2 = ThreatGraph.from_dict(d)
    assert set(g2.nodes.keys()) == set(g.nodes.keys())
    assert g2.edges == g.edges
    assert g2.nodes["B"].title == "b"


def test_atomic_threats():
    g = build_graph([{"id": "B"}, {"id": "A"}])
    nodes = g.atomic_threats()
    assert [n.id for n in nodes] == ["A", "B"]
