"""Control mapping helpers for CoverageBench-SL5.

No SL5 control identifier lives in this repository: knowledge.md §4 forbids
inventing them, and an earlier cycle did exactly that (a built-in table of
invented control codes that made `full_pipeline` look like it had mapped controls).

Until a human supplies a control file (task `T5-CONTROLS`, currently BLOCKED),
the mapper only propagates identifiers that a threat already carries. Otherwise
it maps nothing and says so, instead of manufacturing authority.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_PATH = ROOT / "data" / "rand_vectors" / "rand_38.json"


def _resolve_path(data_path: Any = None) -> Path:
    if data_path is None:
        return DEFAULT_DATA_PATH
    p = Path(data_path)
    if not p.is_absolute() and not p.exists():
        cand = ROOT / p
        if cand.exists():
            p = cand
    return p


def load_control_map(data_path: Any = None) -> Dict[str, List[str]]:
    """Build category -> controls using only identifiers present in the file.

    Empty by construction while no control file exists: `sl5_controls` is `[]`
    on every ground-truth record.
    """
    path = _resolve_path(data_path)
    mapping: Dict[str, List[str]] = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return mapping
    if not isinstance(data, list):
        return mapping
    for item in data:
        if not isinstance(item, dict):
            continue
        category = item.get("category")
        if not category:
            continue
        controls = item.get("sl5_controls", [])
        if not isinstance(controls, list):
            controls = [controls] if controls is not None else []
        clean = [str(c).strip() for c in controls if str(c).strip()]
        key = str(category)
        if clean:
            mapping.setdefault(key, [])
            for c in clean:
                if c not in mapping[key]:
                    mapping[key].append(c)
        else:
            mapping.setdefault(key, [])
    return mapping


class ControlMapper:
    def __init__(self, mapping: Any = None, data_path: Any = None) -> None:
        if mapping is not None:
            self.mapping: Dict[str, List[str]] = {}
            for k, v in dict(mapping).items():
                if isinstance(v, (list, tuple)):
                    self.mapping[str(k)] = [str(x) for x in v if str(x).strip()]
                elif v is not None:
                    self.mapping[str(k)] = [str(v)]
                else:
                    self.mapping[str(k)] = []
        else:
            self.mapping = load_control_map(data_path)
        self.data_path = data_path

    def _get(self, threat: Any, field: str) -> Any:
        if isinstance(threat, dict):
            return threat.get(field, None)
        return getattr(threat, field, None)

    def controls_for_category(self, category: Any) -> List[str]:
        """Controls recorded for this category in the source data (often none)."""
        cat = "" if category is None else str(category)
        return list(self.mapping.get(cat, []))

    def map(self, threat: Any) -> List[str]:
        """Existing identifiers on the threat, else the mapped ones, else nothing."""
        for field in ("sl5_controls", "controls", "sl5"):
            val = self._get(threat, field)
            if val is None:
                continue
            if isinstance(val, str):
                if val.strip():
                    return [val.strip()]
                continue
            if isinstance(val, (list, tuple)):
                out = [str(x).strip() for x in val if str(x).strip()]
                if out:
                    return out
        return self.controls_for_category(self._get(threat, "category"))

    def map_all(self, threats: Any) -> List[Any]:
        if not isinstance(threats, (list, tuple)):
            threats = [threats] if threats is not None else []
        out: List[Any] = []
        for t in threats:
            new = copy.deepcopy(t) if not isinstance(t, dict) else dict(t)
            controls = self.map(t)
            if isinstance(new, dict):
                new["sl5_controls"] = controls
            else:
                try:
                    setattr(new, "sl5_controls", controls)
                except Exception:  # pragma: no cover - immutable objects
                    pass
            out.append(new)
        return out


def map_controls(threat_or_list: Any) -> Any:
    mapper = ControlMapper()
    if isinstance(threat_or_list, (list, tuple)):
        return mapper.map_all(list(threat_or_list))
    return mapper.map(threat_or_list)
