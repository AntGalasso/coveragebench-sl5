#!/usr/bin/env python3
"""Truth gate for CoverageBench-SL5 (knowledge.md §1.4).

    python tools/audit.py            # exit 0 = no hard violation
    python tools/audit.py --root DIR # audit a copy of the repo (used by tests)

`pytest` is not the gate. This is.

Two classes of check:

HARD
    Always fatal. Fabricated provenance, invented data that looks real,
    invented SL5 control codes, a silent fallback to mock, keys in tracked
    files, a weakened .gitignore, results that do not carry their provenance,
    ground truth leaking into the generation/critic code, DONE tasks in
    docs/STATE.md whose evidence does not exist.

TASK-LINKED
    Fatal only once docs/STATE.md marks the owning task DONE. While the task is
    OPEN or BLOCKED the violation is printed on every run as
    "OPEN VIOLATION (declared, task X)": it cannot disappear, and it turns fatal
    the moment the task is marked DONE without being fixed.

Standard library only. No network. Writes nothing outside a temp directory.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# --------------------------------------------------------------------------- #
# Constants

CONTEXT_FILES = ("knowledge.md", "docs/STATE.md")
GT_RELPATH = Path("data/rand_vectors/rand_38.json")
SOURCE_RELPATH = Path("data/source/rand_table5_1.txt")

RAND_CATEGORIES = (
    "Running Unauthorized Code",
    "Compromising Existing Credentials",
    "Undermining the Access Control System Itself",
    "Bypassing Primary Security System Altogether",
    "Nontrivial Access to Data or Networks",
    "Unauthorized Physical Access to Systems",
    "Supply Chain Attacks",
    "Human Intelligence",
    "AI-Specific Attack Vectors",
)

# knowledge.md §4 schema. Values may be null, the keys may not be absent.
GT_FIELDS = (
    "id",
    "category",
    "title",
    "description",
    "asset",
    "prerequisites",
    "capability",
    "in_scope",
    "scope_reason",
    "page",
    "source_quote",
    "verified",
    "provenance",
)

# "Adversary attempts to <x> against the <y>." — the template that shipped in
# Cycle 1..7 with a fabricated page number on every record.
TEMPLATE_DESCRIPTION = re.compile(r"^adversary attempts? to .+ against the .+\.?$", re.I)

# An invented control identifier such as the ones that used to live in src/.
INVENTED_CONTROL = re.compile(r"\bSL5-[A-Z]{2,}-\d{1,3}\b")

SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?i)\bapi[_-]?key\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]"),
    re.compile(r"(?i)\bOPENAI_API_KEY\s*=\s*\S{10,}"),
    re.compile(r"(?i)\bANTHROPIC_API_KEY\s*=\s*\S{10,}"),
)

TEXT_SUFFIXES = {".py", ".md", ".json", ".yaml", ".yml", ".txt", ".toml", ".csv", ".cfg", ".ini", ".tex"}
SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".freebuff",
    ".bus",
    "results",
    "cache",
    ".pytest_cache",
    ".venv",
    "venv",
}
SCAN_DIRS = ("src", "experiments", "scripts", "tests", "data", "configs", "paper", "prompts")

TASK_ROW = re.compile(
    r"^\|\s*([A-Z][A-Z0-9-]+)\s*\|\s*(.+?)\s*\|\s*(DONE|OPEN|IN_PROGRESS|BLOCKED\([^)]*\))\s*\|\s*(.+?)\s*\|$"
)


# --------------------------------------------------------------------------- #
# Result plumbing

class Gate:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.rows: List[Tuple[str, str, str]] = []  # (status, name, detail)
        self.state: Dict[str, str] = {}

    def add(self, status: str, name: str, detail: str = "") -> None:
        self.rows.append((status, name, detail))

    @property
    def hard_failures(self) -> List[Tuple[str, str, str]]:
        return [r for r in self.rows if r[0] == "FAIL"]

    def hard(self, ok: bool, name: str, detail: str = "") -> None:
        self.add("PASS" if ok else "FAIL", name, detail)

    def task_linked(self, task: str, ok: bool, name: str, detail: str = "") -> None:
        """A check owned by a STATE.md task: fatal once that task is DONE."""
        status = self.state.get(task, "OPEN")
        if ok:
            self.add("PASS", f"{name} [{task}]", detail)
        elif status == "DONE":
            self.add("FAIL", f"{name} [{task}]", detail + " | STATE.md marks this DONE")
        elif status.startswith("BLOCKED"):
            self.add("BLOCKED", f"{name} [{task}]", detail)
        else:
            self.add("OPEN", f"{name} [{task}]", detail)


# --------------------------------------------------------------------------- #
# Helpers

def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def iter_text_files(root: Path, dirs: Tuple[str, ...]) -> List[Path]:
    out: List[Path] = []
    for d in dirs:
        base = root / d
        if base.is_file():
            out.append(base)
            continue
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if path.stat().st_size > 400_000:
                    continue
            except OSError:
                continue
            out.append(path)
    return sorted(out)


def load_gt(root: Path) -> List[Dict[str, Any]]:
    path = root / GT_RELPATH
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [r for r in data if isinstance(r, dict)]


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


# --------------------------------------------------------------------------- #
# HARD checks

def check_context_files(gate: Gate) -> None:
    missing = [n for n in CONTEXT_FILES if not (gate.root / n).is_file()]
    small = [n for n in CONTEXT_FILES if (gate.root / n).is_file() and len(read_text(gate.root / n).strip()) < 500]
    gate.hard(not missing and not small, "context files present", f"missing={missing} too_small={small}")


def parse_state(gate: Gate) -> None:
    path = gate.root / "docs" / "STATE.md"
    text = read_text(path)
    tasks: Dict[str, str] = {}
    evidence: Dict[str, str] = {}
    for line in text.splitlines():
        m = TASK_ROW.match(line.strip())
        if not m:
            continue
        task, _title, status, ev = m.groups()
        tasks[task] = status
        evidence[task] = ev
    gate.state = tasks
    gate.hard(len(tasks) >= 5, "STATE.md task table parsed", f"{len(tasks)} tasks")

    # Every DONE task must have evidence that exists.
    problems: List[str] = []
    for task, status in sorted(tasks.items()):
        if status != "DONE":
            continue
        refs = re.findall(r"`([^`]+)`", evidence.get(task, ""))
        if not refs:
            problems.append(f"{task}: DONE with no evidence path")
            continue
        for ref in refs:
            ref = ref.strip()
            if re.fullmatch(r"[0-9a-f]{7,40}", ref):
                continue  # commit hash, checked below
            target = gate.root / ref
            if any(ch in ref for ch in "*?["):
                if not list(gate.root.glob(ref)):
                    problems.append(f"{task}: glob matched nothing: {ref}")
            elif not target.exists():
                problems.append(f"{task}: evidence missing: {ref}")
    gate.hard(not problems, "DONE tasks backed by existing evidence", "; ".join(problems[:6]))


def check_ground_truth(gate: Gate) -> None:
    records = load_gt(gate.root)
    if len(records) != 38:
        gate.hard(False, "ground truth readable", f"{len(records)} records (expected 38)")
        return
    gate.hard(True, "ground truth readable", f"{len(records)} records")

    problems: List[str] = []
    for rec in records:
        rid = rec.get("id", "?")
        for field in GT_FIELDS:
            if field not in rec:
                problems.append(f"{rid}: missing field {field}")
        verified = rec.get("verified")
        if not isinstance(verified, bool):
            problems.append(f"{rid}: verified is not a bool")
            continue
        page = rec.get("page")
        quote = rec.get("source_quote")
        desc = rec.get("description")
        if verified:
            if not isinstance(page, int) or isinstance(page, bool):
                problems.append(f"{rid}: verified but page is not an int")
            if not isinstance(quote, str) or not quote.strip():
                problems.append(f"{rid}: verified but source_quote is empty")
            elif len(quote.split()) > 15:
                problems.append(f"{rid}: source_quote longer than 15 words")
        else:
            if page is not None:
                problems.append(f"{rid}: unverified but page={page!r} (invented provenance)")
            if quote is not None:
                problems.append(f"{rid}: unverified but source_quote set")
        if isinstance(desc, str) and TEMPLATE_DESCRIPTION.match(desc.strip()):
            problems.append(f"{rid}: template description")
    gate.hard(not problems, "no invented provenance in ground truth", "; ".join(problems[:8]))

    # Constant values copied across every record are the Cycle-1..7 failure mode.
    const_problems: List[str] = []
    for field in ("page", "source_quote", "capability", "description"):
        values = [rec.get(field) for rec in records]
        non_null = [v for v in values if v not in (None, "", [], {})]
        if len(non_null) > 2 and len({json.dumps(v, sort_keys=True) for v in non_null}) == 1:
            const_problems.append(f"{field} identical on all {len(non_null)} records")
    provs = [rec.get("provenance") for rec in records]
    non_null_prov = [p for p in provs if p not in (None, "")]
    if len(non_null_prov) > 2 and len(set(map(str, non_null_prov))) == 1:
        if not str(non_null_prov[0]).lower().startswith("unverified"):
            const_problems.append("provenance identical on all records and not marked unverified")
    gate.hard(not const_problems, "no constant value across records", "; ".join(const_problems))

    # Any verified record must be grep-able in the human-supplied source.
    verified = [r for r in records if r.get("verified") is True]
    source_path = gate.root / SOURCE_RELPATH
    if verified:
        if not source_path.is_file():
            gate.hard(
                False,
                "verified vectors traceable to source",
                f"{len(verified)} vectors marked verified but {SOURCE_RELPATH} is absent",
            )
        else:
            source = normalize_ws(read_text(source_path))
            bad = [
                r.get("id", "?")
                for r in verified
                if normalize_ws(str(r.get("source_quote", ""))) not in source
                or str(r.get("page")) not in read_text(source_path)
            ]
            gate.hard(not bad, "verified vectors traceable to source", f"untraceable={bad[:8]}")
    else:
        gate.hard(
            True,
            "verified vectors traceable to source",
            f"none verified yet ({SOURCE_RELPATH} present={source_path.is_file()})",
        )


def check_invented_codes(gate: Gate) -> None:
    hits: List[str] = []
    for path in iter_text_files(gate.root, SCAN_DIRS):
        rel = path.relative_to(gate.root).as_posix()
        text = read_text(path)
        for m in INVENTED_CONTROL.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{rel}:{line} {m.group(0)}")
    gate.hard(not hits, "no invented SL5 control codes", "; ".join(hits[:8]))


def check_templates(gate: Gate) -> None:
    """No templated prose in tracked data files."""
    hits: List[str] = []
    for path in iter_text_files(gate.root, ("data",)):
        rel = path.relative_to(gate.root).as_posix()
        text = read_text(path)
        if path.suffix == ".json":
            for m in TEMPLATE_DESCRIPTION.finditer(text):
                hits.append(f"{rel}: template description")
                break
        else:
            rows = [ln for ln in text.splitlines() if ln.startswith("|")]
            if len(rows) > 10:
                cells = [ln.split("|")[2:-1] for ln in rows[2:]]
                reasons = [c[-1].strip() for c in cells if len(c) >= 2]
                if len(reasons) > 8 and len(set(reasons)) == 1:
                    hits.append(f"{rel}: {len(reasons)} table rows share one identical reason")
    gate.hard(not hits, "no templated data tables", "; ".join(hits[:6]))


def check_no_ground_truth_leak(gate: Gate) -> None:
    """Generator, critic and mock must not carry RAND ground truth."""
    targets = ("src/models/generator.py", "src/models/critic.py", "src/models/llm_client.py")
    hits: List[str] = []
    for rel in targets:
        path = gate.root / rel
        if not path.is_file():
            continue
        text = read_text(path)
        for needle in ("rand_38", "load_ground_truth", "ground_truth_path", "source_quote"):
            if needle in text:
                hits.append(f"{rel}: references {needle}")
        for cat in RAND_CATEGORIES:
            if cat in text:
                hits.append(f"{rel}: names RAND category {cat!r}")
    gate.hard(not hits, "no ground truth in generation/critic", "; ".join(hits[:8]))


# forbidden in src/evaluation/matching.py: id equality and lexical similarity
ID_LEAK_PATTERNS = (
    (re.compile(r"\bexact_match\b"), "exact_match"),
    (re.compile(r"(?i)\bjaccard\b"), "token Jaccard"),
    (re.compile(r"\bsemantic_similarity\b"), "lexical similarity"),
    (re.compile(r"\b_id_of\b"), "reads the vector id"),
    (re.compile(r"\[[\"']id[\"']\]|\.get\(\s*[\"']id[\"']"), "reads the vector id"),
    (re.compile(r"(?i)\bids?\b\s*(==|!=)"), "compares vector ids"),
)


def check_matching_has_no_id_leak(gate: Gate) -> None:
    """HARD: the matcher may not decide coverage from ids or surface tokens."""
    path = gate.root / "src" / "evaluation" / "matching.py"
    text = read_text(path)
    hits = [label for pattern, label in ID_LEAK_PATTERNS if pattern.search(text)]
    gate.hard(
        bool(text.strip()) and not hits,
        "matching never compares vector ids or tokens",
        f"matching.py missing={not text.strip()} found={hits}",
    )


def check_no_secrets(gate: Gate) -> None:
    hits: List[str] = []
    for path in iter_text_files(gate.root, SCAN_DIRS + ("docs",)):
        rel = path.relative_to(gate.root).as_posix()
        text = read_text(path)
        for pattern in SECRET_PATTERNS:
            m = pattern.search(text)
            if m:
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{rel}:{line} {pattern.pattern[:24]}")
                break
    gate.hard(not hits, "no credentials in tracked files", "; ".join(hits[:6]))


def check_gitignore(gate: Gate) -> None:
    text = read_text(gate.root / ".gitignore")
    entries = {ln.strip().lstrip("/").rstrip("/") for ln in text.splitlines() if ln.strip()}
    required = ("results", "cache", "data/source")
    missing = [r for r in required if r not in entries]
    tracked: List[str] = []
    try:
        out = subprocess.run(
            ["git", "-C", str(gate.root), "ls-files"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if out.returncode == 0:
            for rel in out.stdout.splitlines():
                rel = rel.replace("\\", "/")
                if rel.startswith("results/") or rel.startswith("cache/") or rel.startswith("data/source/"):
                    tracked.append(rel)
    except (OSError, subprocess.SubprocessError):
        pass
    gate.hard(
        not missing and not tracked,
        "gitignore covers results/cache/data/source",
        f"missing={missing} tracked={tracked[:5]}",
    )


def check_results_provenance(gate: Gate) -> None:
    """Every result record must carry provider/model/mock, and mock results must not be cited."""
    results_dir = gate.root / "results"
    problems: List[str] = []
    mock_sources: List[str] = []
    if results_dir.is_dir():
        for path in sorted(results_dir.rglob("*.json")):
            try:
                data = json.loads(read_text(path))
            except json.JSONDecodeError:
                continue
            items = data if isinstance(data, list) else data.get("results", []) if isinstance(data, dict) else []
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                if not ("metrics" in item or "method" in item):
                    continue
                for key in ("provider", "model", "mock"):
                    if key not in item:
                        problems.append(f"{path.name}: record without {key}")
                        break
                if item.get("mock") is True:
                    mock_sources.append(path.name)
    paper_hits: List[str] = []
    if mock_sources:
        paper_dir = gate.root / "paper"
        for path in paper_dir.glob("*.md") if paper_dir.is_dir() else []:
            text = read_text(path)
            for name in set(mock_sources):
                if name in text:
                    paper_hits.append(f"{path.name} cites {name}")
    gate.hard(
        not problems and not paper_hits,
        "results carry provenance, mock never cited",
        "; ".join((problems + paper_hits)[:6]),
    )


def check_fail_closed(gate: Gate) -> None:
    """A live run without a key must fail loudly, not fall back to mock."""
    env = dict(os.environ)
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        env.pop(key, None)
    problems: List[str] = []
    for provider in ("openai", "anthropic"):
        tmpdir = tempfile.mkdtemp(prefix="cbsl5-audit-")
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(gate.root / "experiments" / "run_live.py"),
                    "--provider",
                    provider,
                    "--no-plots",
                    "--output-dir",
                    tmpdir,
                ],
                cwd=str(gate.root),
                env=env,
                capture_output=True,
                text=True,
                timeout=300,
            )
        except subprocess.SubprocessError as exc:  # pragma: no cover - environment dependent
            problems.append(f"{provider}: could not run ({exc})")
            continue
        blob = (proc.stdout or "") + (proc.stderr or "")
        wrote = list(Path(tmpdir).glob("*.json"))
        if proc.returncode == 0:
            problems.append(f"{provider}: exit 0 without a key (silent fallback)")
        if wrote:
            problems.append(f"{provider}: wrote {[p.name for p in wrote]} without a key")
        if provider.upper() + "_API_KEY" not in blob:
            problems.append(f"{provider}: error message does not name the missing env var")
    gate.hard(not problems, "live run without key fails closed", "; ".join(problems[:6]))


# --------------------------------------------------------------------------- #
# TASK-LINKED checks

def check_gt_verified(gate: Gate) -> None:
    records = load_gt(gate.root)
    verified = [r for r in records if r.get("verified") is True]
    gate.task_linked(
        "T0-GT",
        bool(verified),
        "ground truth verified against rand_table5_1.txt",
        f"{len(verified)}/{len(records)} verified",
    )


def check_judge_matching(gate: Gate) -> None:
    path = gate.root / "src/evaluation/matching.py"
    text = read_text(path)
    bad: List[str] = []
    if "judge" not in text.lower():
        bad.append("no LLM judge")
    gate.task_linked("T0-M", not bad, "matching is judge-based, no id/Jaccard", ", ".join(bad))


def check_validity_controls(gate: Gate) -> None:
    base = gate.root / "tests" / "validity"
    files = sorted(p.name for p in base.glob("test_*.py")) if base.is_dir() else []
    gate.task_linked("T0-VALIDITY", len(files) >= 5, "validity controls present", f"files={files}")


def check_adjudication(gate: Gate) -> None:
    path = gate.root / "results" / "adjudication_sample.csv"
    gate.task_linked("T0-PREC", path.is_file(), "human adjudication sample exists", str(path))


def check_client_infra(gate: Gate) -> None:
    path = gate.root / "src/models/llm_client.py"
    text = read_text(path)
    needed = {
        "cache": re.search(r"cache", text, re.I) is not None,
        "retry": re.search(r"retry|backoff", text, re.I) is not None,
        "timeout": re.search(r"timeout\s*=\s*120|120", text) is not None,
        "usage": re.search(r"usage|prompt_tokens|cost", text, re.I) is not None,
    }
    missing = [k for k, v in needed.items() if not v]
    gate.task_linked("T1-CLIENT", not missing, "llm_client has cache/retry/timeout/usage", f"missing={missing}")


def check_runner_infra(gate: Gate) -> None:
    est = gate.root / "scripts" / "estimate_budget.py"
    grid = gate.root / "experiments" / "run_grid.py"
    budget = any(
        "BUDGET_TOKENS" in read_text(p) for p in iter_text_files(gate.root, ("experiments", "scripts"))
    )
    missing = [n for n, ok in (("scripts/estimate_budget.py", est.is_file()), ("experiments/run_grid.py", grid.is_file()), ("BUDGET_TOKENS", budget)) if not ok]
    gate.task_linked("T1-RUNNER", not missing, "grid runner + budget guard", f"missing={missing}")


def check_result_provenance_task(gate: Gate) -> None:
    common = read_text(gate.root / "experiments/common.py")
    ok = all(k in common for k in ("provider", "model", "mock", "ground_truth_verified"))
    gate.task_linked("T1-PROV", ok, "results carry provider/model/mock/ground_truth_verified", "")


def check_prompts(gate: Gate) -> None:
    base = gate.root / "prompts"
    files = sorted(p.name for p in base.glob("*.txt")) if base.is_dir() else []
    ids = [f"c{i}" for i in range(9)]
    present = [i for i in ids if any(i in f.lower() for f in files)]
    gate.task_linked("T2-PROMPTS", len(present) >= 8, "condition prompts C0-C8 present", f"files={files}")


def check_prereg(gate: Gate) -> None:
    path = gate.root / "docs" / "PREREG.md"
    gate.task_linked("T4-PREREG", path.is_file(), "PREREG exists", str(path))


def check_report_register(gate: Gate) -> None:
    report = gate.root / "results" / "REPORT.md"
    test = gate.root / "tests" / "test_claims_register.py"
    gate.task_linked(
        "T5-REPORT",
        report.is_file() and test.is_file(),
        "REPORT.md with claim register + verification test",
        f"report={report.is_file()} test={test.is_file()}",
    )


# --------------------------------------------------------------------------- #
# Main

TASK_CHECKS = (
    check_gt_verified,
    check_judge_matching,
    check_validity_controls,
    check_adjudication,
    check_client_infra,
    check_runner_infra,
    check_result_provenance_task,
    check_prompts,
    check_prereg,
    check_report_register,
)


def run_audit(root: Path) -> Gate:
    gate = Gate(root)
    gate.hard(root.is_dir(), "root exists", str(root))
    if not root.is_dir():
        return gate
    check_context_files(gate)
    parse_state(gate)
    check_ground_truth(gate)
    check_invented_codes(gate)
    check_matching_has_no_id_leak(gate)
    check_templates(gate)
    check_no_ground_truth_leak(gate)
    check_no_secrets(gate)
    check_gitignore(gate)
    check_results_provenance(gate)
    check_fail_closed(gate)
    for check in TASK_CHECKS:
        check(gate)
    return gate


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="CoverageBench-SL5 truth gate.")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--quiet", action="store_true", help="Only print failures and the summary.")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()

    gate = run_audit(root)

    counts: Dict[str, int] = {}
    for status, _name, _detail in gate.rows:
        counts[status] = counts.get(status, 0) + 1

    print(f"CoverageBench-SL5 truth gate - root={root}")
    print("-" * 78)
    for status, name, detail in gate.rows:
        if args.quiet and status == "PASS":
            continue
        suffix = f" - {detail}" if detail else ""
        if status == "OPEN":
            print(f"OPEN VIOLATION (declared, task {name.split('[')[-1].rstrip(']')}): {name.split(' [')[0]}{suffix}")
        elif status == "BLOCKED":
            print(f"BLOCKED (declared): {name.split(' [')[0]}{suffix}")
        else:
            print(f"{status}: {name}{suffix}")

    print("-" * 78)
    print(
        "summary: "
        + " ".join(f"{k}={counts.get(k, 0)}" for k in ("PASS", "FAIL", "OPEN", "BLOCKED"))
    )
    if gate.hard_failures:
        print(f"RESULT: FAIL - {len(gate.hard_failures)} hard violation(s)")
        return 1
    open_tasks = sorted({n.split("[")[-1].rstrip("]") for s, n, _ in gate.rows if s == "OPEN"})
    if open_tasks:
        print(f"RESULT: PASS (with {len(open_tasks)} declared open task(s): {', '.join(open_tasks)})")
    else:
        print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
