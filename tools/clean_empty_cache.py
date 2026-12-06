#!/usr/bin/env python3
"""Remove only cache entries whose stored text/verdicts are empty.

Handles:
- LLMClient disk cache: entries with ``text`` empty or whitespace-only.
- BatchJudge verdict cache: entries with empty ``verdicts``.

Never deletes a non-empty entry. Safe to run repeatedly.
"""
from __future__ import annotations

import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
CACHE_ROOT = _ROOT / "cache"


def _is_empty_entry(path: Path) -> bool:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    if isinstance(data, dict):
        if "text" in data:
            return not str(data.get("text") or "").strip()
        if "verdicts" in data:
            v = data.get("verdicts")
            return not v or (isinstance(v, dict) and len(v) == 0)
    return False


def main() -> int:
    removed = 0
    kept = 0
    for cache_dir in CACHE_ROOT.rglob("*.json"):
        if _is_empty_entry(cache_dir):
            cache_dir.unlink()
            removed += 1
        else:
            kept += 1
    print(f"clean_empty_cache: removed={removed} kept={kept}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())