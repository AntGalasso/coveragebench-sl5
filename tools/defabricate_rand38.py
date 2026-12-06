#!/usr/bin/env python3
"""One-time, idempotent migration: strip fabricated provenance from RAND-38.

Background
----------
Cycles 1-7 wrote `page: 42` on all 38 vectors, a description produced by the
template "Adversary attempts to <title> against the <asset>.", a constant
`capability: ["OC1", "OC2"]`, and a constant provenance string. None of those
values came from `data/source/rand_table5_1.txt`; the source file is not in this
repository. They are placeholders that look real, which knowledge.md §1.1
forbids outright.

What this migration does
------------------------
Each record keeps its structure but every unverifiable field becomes explicitly
unknown:

    verified: false        page: null         source_quote: null
    description: null      capability: null   in_scope_verified: false
    provenance: "unverified - awaiting data/source/rand_table5_1.txt (H1)"
    status: "unverified_hypothesis"

`id`, `category`, `title`, `asset`, `prerequisites`, `in_scope` and
`sl5_controls` are kept as *hypotheses* so the pipeline can be exercised; they
are never ground truth and must not be reported as such. The extra
`capability_level` field (not in the v5 schema) is removed: its value had no
source.

The script is idempotent: running it twice changes nothing the second time.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "data" / "rand_vectors" / "rand_38.json"

UNVERIFIED_PROVENANCE = "unverified - awaiting data/source/rand_table5_1.txt (H1)"
STATUS = "unverified_hypothesis"

# Fields whose value is only knowable from the RAND source document.
UNKNOWN_FIELDS = ("page", "source_quote", "description", "capability")


def migrate_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for rec in records:
        if not isinstance(rec, dict):
            continue
        new = dict(rec)
        for field in UNKNOWN_FIELDS:
            new[field] = None
        new["verified"] = False
        new["in_scope_verified"] = False
        new["provenance"] = UNVERIFIED_PROVENANCE
        new["status"] = STATUS
        new.setdefault("scope_reason", None)
        if not isinstance(new.get("sl5_controls"), list):
            new["sl5_controls"] = []
        out.append(new)
    return out


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(description="Strip fabricated provenance from rand_38.json.")
    parser.add_argument("--path", default=str(DEFAULT_PATH))
    parser.add_argument("--check", action="store_true", help="Report changes without writing.")
    args = parser.parse_args(argv)

    path = Path(args.path)
    records = json.loads(path.read_text(encoding="utf-8"))
    migrated = migrate_records(records)

    changed = sum(1 for a, b in zip(records, migrated) if a != b)
    if args.check:
        print(f"{changed}/{len(migrated)} records would change")
        return 0
    path.write_text(json.dumps(migrated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"migrated {len(migrated)} records ({changed} changed) -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
