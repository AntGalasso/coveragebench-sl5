"""Attack tree construction from atomic threats."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List

from .threat_graph import ThreatNode, normalize_threat


@dataclass
class AttackTreeNode:
    id: str = ""
    label: str = ""
    children: List["AttackTreeNode"] = field(default_factory=list)
    is_leaf: bool = False


class AttackTree:
    def __init__(self, root: AttackTreeNode) -> None:
        self.root = root

    @classmethod
    def from_threats(cls, threats: List[Any], root_label: str = "Compromise model weights") -> "AttackTree":
        root = AttackTreeNode(id="root", label=root_label, children=[], is_leaf=False)
        # group by category preserving first-seen order
        groups: dict[str, list[Any]] = {}
        order: list[str] = []
        for t in threats:
            tn = t if isinstance(t, ThreatNode) else normalize_threat(t)
            cat = tn.category if tn.category else "Uncategorized"
            if cat not in groups:
                groups[cat] = []
                order.append(cat)
            groups[cat].append(tn)
        for cat in order:
            cat_node = AttackTreeNode(id=f"cat:{cat}", label=cat, children=[], is_leaf=False)
            for tn in groups[cat]:
                leaf = AttackTreeNode(id=tn.id, label=tn.title if tn.title else tn.id, children=[], is_leaf=True)
                cat_node.children.append(leaf)
            root.children.append(cat_node)
        return cls(root)

    def leaves(self) -> List[AttackTreeNode]:
        out: List[AttackTreeNode] = []

        def walk(node: AttackTreeNode) -> None:
            if node.is_leaf:
                out.append(node)
                return
            for c in node.children:
                walk(c)

        walk(self.root)
        return out

    def paths(self) -> List[List[str]]:
        out: List[List[str]] = []

        def walk(node: AttackTreeNode, acc: List[str]) -> None:
            new_acc = acc + [node.label]
            if node.is_leaf or not node.children:
                if node.is_leaf:
                    out.append(new_acc)
                return
            for c in node.children:
                walk(c, new_acc)

        if self.root.is_leaf:
            out.append([self.root.label])
            return out
        walk(self.root, [])
        # if root has no leaf children, include root path
        if not out:
            out.append([self.root.label])
        return out

    def depth(self) -> int:
        def d(node: AttackTreeNode) -> int:
            if not node.children:
                return 1
            return 1 + max(d(c) for c in node.children)
        return d(self.root)

    def size(self) -> int:
        def s(node: AttackTreeNode) -> int:
            return 1 + sum(s(c) for c in node.children)
        return s(self.root)
