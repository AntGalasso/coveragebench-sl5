"""Atomic threat graph utilities for CoverageBench-SL5."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union


@dataclass
class ThreatNode:
    id: str = ""
    title: str = ""
    category: str = ""
    asset: str = ""
    prerequisites: List[str] = field(default_factory=list)
    capability_level: str = "unknown"
    in_scope: bool = True
    sl5_controls: List[str] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


def _as_list_str(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(x) for x in value]
    if isinstance(value, str):
        return [value] if value.strip() != "" else []
    return [str(value)]


def _slugify(text: str) -> str:
    out = []
    for ch in text.lower():
        if ch.isalnum():
            out.append(ch)
        elif ch in (" ", "-", "_"):
            out.append("-")
    slug = "".join(out).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug


def normalize_threat(raw: Any) -> ThreatNode:
    if isinstance(raw, ThreatNode):
        return raw
    if not isinstance(raw, dict):
        raw = {"title": str(raw)}
    rid = raw.get("id")
    if rid is None or str(rid).strip() == "":
        rid = raw.get("slug")
    if rid is None or str(rid).strip() == "":
        rid = "V?"
    title = raw.get("title", raw.get("name", ""))
    category = raw.get("category", raw.get("type", ""))
    asset = raw.get("asset", raw.get("target", ""))
    prereq = raw.get("prerequisites", raw.get("prereqs", raw.get("prerequisites_list", [])))
    level = raw.get("capability_level", raw.get("level", "unknown"))
    in_scope = raw.get("in_scope", raw.get("inScope", True))
    controls = raw.get("sl5_controls", raw.get("controls", raw.get("sl5", [])))
    return ThreatNode(
        id=str(rid),
        title=str(title) if title is not None else "",
        category=str(category) if category is not None else "",
        asset=str(asset) if asset is not None else "",
        prerequisites=_as_list_str(prereq),
        capability_level=str(level) if level is not None else "unknown",
        in_scope=bool(in_scope),
        sl5_controls=_as_list_str(controls),
        raw=dict(raw),
    )


class ThreatGraph:
    def __init__(self) -> None:
        self.nodes: Dict[str, ThreatNode] = {}
        self.edges: List[Tuple[str, str]] = []

    def add_node(self, node: Union[ThreatNode, dict, Any]) -> ThreatNode:
        tn = node if isinstance(node, ThreatNode) else normalize_threat(node)
        self.nodes[tn.id] = tn
        return tn

    def add_edge(self, src: str, dst: str) -> None:
        self.edges.append((str(src), str(dst)))

    def predecessors(self, node_id: str) -> List[str]:
        nid = str(node_id)
        return [s for (s, d) in self.edges if d == nid]

    def successors(self, node_id: str) -> List[str]:
        nid = str(node_id)
        return [d for (s, d) in self.edges if s == nid]

    def topological_order(self) -> List[str]:
        # Kahn's algorithm, deterministic.
        node_ids = sorted(self.nodes.keys())
        indeg = {n: 0 for n in node_ids}
        adj: Dict[str, List[str]] = {n: [] for n in node_ids}
        for (s, d) in self.edges:
            if s in indeg and d in indeg:
                adj[s].append(d)
                indeg[d] += 1
            # edges involving unknown nodes are ignored for ordering
        # ensure adjacency sorted
        for n in adj:
            adj[n] = sorted(set(adj[n]))
        queue = sorted([n for n in node_ids if indeg[n] == 0])
        order: List[str] = []
        while queue:
            cur = queue.pop(0)
            order.append(cur)
            for nxt in adj.get(cur, []):
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    queue.append(nxt)
                    queue.sort()
        # append any remaining (cycle) in sorted order
        for n in node_ids:
            if n not in order:
                order.append(n)
        return order

    def atomic_threats(self) -> List[ThreatNode]:
        return [self.nodes[k] for k in sorted(self.nodes.keys())]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": {k: {
                "id": v.id,
                "title": v.title,
                "category": v.category,
                "asset": v.asset,
                "prerequisites": list(v.prerequisites),
                "capability_level": v.capability_level,
                "in_scope": v.in_scope,
                "sl5_controls": list(v.sl5_controls),
                "raw": v.raw,
            } for k, v in self.nodes.items()},
            "edges": [list(e) for e in self.edges],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ThreatGraph":
        g = cls()
        nodes = data.get("nodes", {}) if isinstance(data, dict) else {}
        if isinstance(nodes, dict):
            for k, v in nodes.items():
                if isinstance(v, dict):
                    g.add_node(v)
                else:
                    g.add_node({"id": k})
        for e in data.get("edges", []) if isinstance(data, dict) else []:
            if isinstance(e, (list, tuple)) and len(e) >= 2:
                g.add_edge(e[0], e[1])
        return g


def build_graph(threats: List[Any]) -> ThreatGraph:
    g = ThreatGraph()
    normalized: List[ThreatNode] = []
    for t in threats:
        tn = t if isinstance(t, ThreatNode) else normalize_threat(t)
        normalized.append(tn)
        g.add_node(tn)
    for tn in normalized:
        for p in tn.prerequisites:
            g.add_edge(str(p), tn.id)
    return g
