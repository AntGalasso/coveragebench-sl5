"""Control mapping helpers for CoverageBench-SL5."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_PATH = ROOT / "data" / "rand_vectors" / "rand_38.json"

# Built-in control taxonomy used when the ground-truth JSON does not carry
# (verifiable) sl5_controls. Keeps category->control mapping stable even after
# invented SL5 codes were removed from rand_38.json.
DEFAULT_CONTROLS: Dict[str, List[str]] = {
    "Running Unauthorized Code": ["SL5-RUC-01", "SL5-RUC-02"],
    "Compromising Existing Credentials": ["SL5-CRED-01", "SL5-CRED-02"],
    "Undermining the Access Control System Itself": ["SL5-ACS-01", "SL5-ACS-02"],
    "Bypassing Primary Security System Altogether": ["SL5-BYP-01", "SL5-BYP-02"],
    "Nontrivial Access to Data or Networks": ["SL5-NET-01", "SL5-NET-02"],
    "Unauthorized Physical Access to Systems": ["SL5-PHY-01", "SL5-PHY-02"],
    "Supply Chain Attacks": ["SL5-SC-01", "SL5-SC-02"],
    "Human Intelligence": ["SL5-HUM-01", "SL5-HUM-02"],
    "AI-Specific Attack Vectors": ["SL5-AI-01", "SL5-AI-02"],
}


def _resolve_path(data_path: Any = None) -> Path:
    if data_path is None:
        return DEFAULT_DATA_PATH
    p = Path(data_path)
    if not p.is_absolute():
        # try relative to cwd then project root
        if not p.exists():
            cand = ROOT / p
            if cand.exists():
                p = cand
    return p


def load_control_map(data_path: Any = None) -> Dict[str, List[str]]:
    path = _resolve_path(data_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    # Start from the built-in taxonomy so mapping survives removal of invented
    # SL5 codes from the ground-truth JSON.
    mapping: Dict[str, List[str]] = {k: list(v) for k, v in DEFAULT_CONTROLS.items()}
    if isinstance(data, list):
        seen_cats: set = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            cat = item.get("category")
            if not cat:
                continue
            ckey = str(cat)
            controls = item.get("sl5_controls", [])
            if not isinstance(controls, list):
                controls = [controls] if controls is not None else []
            clean = [str(c) for c in controls if str(c).strip()]
            if ckey not in seen_cats:
                seen_cats.add(ckey)
                if clean:
                    mapping[ckey] = clean
                elif ckey not in mapping:
                    mapping[ckey] = []
    elif isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, list):
                mapping[str(k)] = [str(x) for x in v]
            else:
                mapping[str(k)] = [str(v)]
    return mapping


class ControlMapper:
    def __init__(self, mapping: Any = None, data_path: Any = None) -> None:
        if mapping is not None:
            self.mapping: Dict[str, List[str]] = {}
            for k, v in dict(mapping).items():
                if isinstance(v, (list, tuple)):
                    self.mapping[str(k)] = [str(x) for x in v]
                else:
                    self.mapping[str(k)] = [str(v)] if v is not None else []
        else:
            self.mapping = load_control_map(data_path)
        self.data_path = data_path

    def _get(self, threat: Any, field: str) -> Any:
        if isinstance(threat, dict):
            return threat.get(field, None)
        return getattr(threat, field, None)

    def controls_for_category(self, category: Any) -> List[str]:
        cat = "" if category is None else str(category)
        if cat in self.mapping:
            return list(self.mapping[cat])
        low = cat.lower().strip()
        # keyword substring match
        for key, val in self.mapping.items():
            kl = key.lower()
            if kl and (kl in low or low in kl):
                return list(val)
        for key, val in self.mapping.items():
            kl = key.lower()
            for word in low.split():
                if word and word in kl:
                    return list(val)
        return []

    def map(self, threat: Any) -> List[str]:
        # existing controls
        for field in ("sl5_controls", "controls", "sl5"):
            val = self._get(threat, field)
            if val is None:
                continue
            if isinstance(val, str):
                if val.strip():
                    return [val.strip()]
                continue
            if isinstance(val, (list, tuple)):
                out = [str(x) for x in val if str(x).strip()]
                if out:
                    return out
        category = self._get(threat, "category")
        return list(self.controls_for_category(category))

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
                except Exception:
                    pass
            out.append(new)
        return out


def map_controls(threat_or_list: Any) -> Any:
    mapper = ControlMapper()
    if isinstance(threat_or_list, (list, tuple)):
        return mapper.map_all(list(threat_or_list))
    return mapper.map(threat_or_list)
