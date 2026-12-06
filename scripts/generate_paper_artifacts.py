"""Generate paper artifacts (tables + figures) from experiment results.

Reads JSON/CSV outputs produced by the experiment runners and writes
Markdown/LaTeX tables plus PNG figures (matplotlib Agg backend). No network.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

ROOT = _ROOT

RESULT_JSON_NAMES = [
    "baseline_results.json",
    "pipeline_results.json",
    "ablation_results.json",
    "run_all_summary.json",
    "live_results.json",
]

SUMMARY_CSV_NAMES = [
    "baseline_summary.csv",
    "pipeline_summary.csv",
    "ablation_summary.csv",
    "live_summary.csv",
]

# A cell with no verified, non-mock run carries this literal string. It is never
# replaced by an estimate: a paper number must be traceable to results/.
PENDING_RUN = "PENDING_RUN"
DEFAULT_PLANNED_CONDITIONS = ("C0", "C4", "C6")
RUNLOG_PATH = ROOT / "docs" / "RUNLOG.md"


def _is_reportable(raw: Any) -> bool:
    """Only real, judged runs on verified ground truth may enter a paper table."""
    if not isinstance(raw, dict):
        return False
    if raw.get("mock") is not False:
        return False
    if raw.get("ground_truth_verified") is not True:
        return False
    return bool(raw.get("provider")) and bool(raw.get("model"))


def _planned_conditions() -> List[str]:
    path = ROOT / "configs" / "experiment.yaml"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        conditions = [str(c) for c in data.get("conditions", [])]
    except (OSError, json.JSONDecodeError, AttributeError):
        conditions = list(DEFAULT_PLANNED_CONDITIONS)
    return conditions or list(DEFAULT_PLANNED_CONDITIONS)


def _runlog_hash() -> str:
    try:
        import hashlib

        return hashlib.sha256(RUNLOG_PATH.read_bytes()).hexdigest()
    except OSError:
        return "missing"


def _import_matplotlib():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt
    except ImportError:
        return None


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _result_metrics(result: Any) -> Dict[str, Any]:
    if isinstance(result, dict):
        if isinstance(result.get("metrics"), dict):
            return result["metrics"]
        return result
    return {}


def _result_method(result: Any, index: int = 0) -> str:
    if isinstance(result, dict):
        for key in ("method", "name", "variant"):
            if key in result and result[key] is not None:
                return str(result[key])
    return f"run_{index}"


def _has_method_info(raw: Any) -> bool:
    if not isinstance(raw, dict):
        return False
    if "metrics" in raw:
        return True
    for key in ("method", "name", "variant", "precision", "recall", "f1"):
        if key in raw:
            return True
    return False


def _collect_json_records(results_dir: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    seen_sources: set = set()
    for name in RESULT_JSON_NAMES:
        matches = sorted(results_dir.rglob(name)) if results_dir.exists() else []
        for path in matches:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            source = name
            rel = path.relative_to(results_dir) if path.is_absolute() else path
            source_label = str(rel.parent) if str(rel.parent) != "." else name
            if source_label and source_label != ".":
                source = f"{source_label}/{name}"
            else:
                source = name
            if isinstance(data, list):
                for idx, item in enumerate(data):
                    if isinstance(item, dict) and _has_method_info(item) and _is_reportable(item):
                        records.append({"source": source, "raw": item, "index": idx})
            elif isinstance(data, dict):
                if isinstance(data.get("results"), list):
                    for idx, item in enumerate(data["results"]):
                        if isinstance(item, dict) and _has_method_info(item) and _is_reportable(item):
                            records.append({"source": source, "raw": item, "index": idx})
                # run_all_summary and similar dicts without per-method metrics are skipped
            seen_sources.add(name)
    return records


def _collect_csv_records(results_dir: Path, json_sources: set) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    if not results_dir.exists():
        return records
    for name in SUMMARY_CSV_NAMES:
        matches = sorted(results_dir.rglob(name))
        for path in matches:
            # skip if corresponding json present in same dir
            json_name = name.replace("_summary.csv", "_results.json").replace("live_", "pipeline_") if False else None
            # map csv -> json
            stem = name.replace("_summary.csv", "")
            if stem == "live":
                json_candidate = "live_results.json"
            else:
                json_candidate = f"{stem}_results.json"
            same_dir_json = path.parent / json_candidate
            if same_dir_json.exists():
                continue
            try:
                with path.open("r", encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)
            except OSError:
                continue
            rel = path.relative_to(results_dir) if path.is_absolute() else path
            source_label = str(rel.parent) if str(rel.parent) != "." else name
            source = f"{source_label}/{name}" if source_label and source_label != "." else name
            for idx, row in enumerate(rows):
                if not isinstance(row, dict):
                    continue
                method = row.get("method") or row.get("name") or f"run_{idx}"
                metrics = {
                    "total_pred": _to_int(row.get("total_pred")),
                    "unique_pred": _to_int(row.get("unique_pred")),
                    "matched": _to_int(row.get("matched")),
                    "precision": _to_float(row.get("precision")),
                    "recall": _to_float(row.get("recall")),
                    "f1": _to_float(row.get("f1")),
                    "duplicate_rate": _to_float(row.get("duplicate_rate")),
                    "category_recall": {},
                    "coverage_curve": [],
                    "cost_summary": {
                        "total_tokens": _to_int(row.get("total_tokens")),
                        "total_cost_usd": _to_float(row.get("total_cost_usd")),
                    },
                }
                raw = {"method": method, "metrics": metrics}
                records.append({"source": source, "raw": raw, "index": idx})
    return records


def _collect_records(results_dir: Any) -> List[Dict[str, Any]]:
    rd = Path(results_dir)
    if not rd.is_absolute():
        cand = ROOT / rd
        if cand.exists():
            rd = cand
    # CSV summaries carry no provenance, so they cannot be traced to a run and
    # are never promoted into a paper table.
    records = _collect_json_records(rd)
    # sort for determinism
    records.sort(key=lambda r: (str(r.get("source", "")), _result_method(r["raw"], r.get("index", 0)), r.get("index", 0)))
    return records


def _metrics_row(record: Dict[str, Any]) -> Dict[str, Any]:
    raw = record["raw"]
    metrics = _result_metrics(raw)
    method = _result_method(raw, record.get("index", 0))
    cost = metrics.get("cost_summary", {}) if isinstance(metrics.get("cost_summary"), dict) else {}
    return {
        "source": record.get("source", ""),
        "method": method,
        "condition": raw.get("condition") or "",
        "total_pred": metrics.get("total_pred", 0),
        "unique_pred": metrics.get("unique_pred", 0),
        "matched": metrics.get("matched", 0),
        "precision": _to_float(metrics.get("precision", 0.0)),
        "recall": _to_float(metrics.get("recall", 0.0)),
        "f1": _to_float(metrics.get("f1", 0.0)),
        "duplicate_rate": _to_float(metrics.get("duplicate_rate", 0.0)),
        "total_tokens": cost.get("total_tokens", 0) if isinstance(cost, dict) else 0,
        "total_cost_usd": _to_float(cost.get("total_cost_usd", 0.0)) if isinstance(cost, dict) else 0.0,
    }


def _fmt(x: Any) -> str:
    if isinstance(x, float):
        return f"{x:.4f}"
    return str(x)


def _planning_row(condition: str) -> Dict[str, Any]:
    return {
        "source": "planned",
        "method": f"condition {condition}",
        "condition": condition,
        "total_pred": PENDING_RUN,
        "unique_pred": PENDING_RUN,
        "matched": PENDING_RUN,
        "precision": PENDING_RUN,
        "recall": PENDING_RUN,
        "f1": PENDING_RUN,
        "duplicate_rate": PENDING_RUN,
        "total_tokens": PENDING_RUN,
        "total_cost_usd": PENDING_RUN,
    }


def pending_rows(existing: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One PENDING_RUN row per planned condition that has no reportable run."""
    seen = {str(row.get("condition") or "") for row in existing}
    if not existing:
        seen = set()
    return [_planning_row(c) for c in _planned_conditions() if c not in seen]


def _render_markdown(
    rows: List[Dict[str, Any]],
    pending: List[Dict[str, Any]] | None = None,
    runlog_hash: str | None = None,
) -> str:
    pending = list(pending or [])
    lines = ["# Experiment Results", ""]
    if runlog_hash:
        lines.append(f"RUNLOG sha256: `{runlog_hash}`")
        lines.append("")
    lines.append(f"Reportable runs: {len(rows)}. Pending cells: {len(pending)}.")
    lines.append("")
    if not rows:
        lines.append(
            "No verified, non-mock run exists in `results/`. Every numeric cell is "
            f"`{PENDING_RUN}` until one does; nothing here is an estimate."
        )
        lines.append("")
    headers = ["Source", "Method", "Condition", "Pred", "Unique", "Matched", "Precision", "Recall", "F1", "DupRate", "Tokens", "CostUSD"]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["---"] * len(headers)) + "|")
    for r in list(rows) + pending:
        vals = [
            r["source"], r["method"], r.get("condition", ""), r["total_pred"], r["unique_pred"], r["matched"],
            _fmt(r["precision"]), _fmt(r["recall"]), _fmt(r["f1"]), _fmt(r["duplicate_rate"]),
            r["total_tokens"], _fmt(r["total_cost_usd"]),
        ]
        lines.append("| " + " | ".join(str(v) for v in vals) + " |")
    lines.append("")
    return "\n".join(lines)


def _tex_value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _render_latex(rows: List[Dict[str, Any]], pending: List[Dict[str, Any]] | None = None) -> str:
    pending = list(pending or [])
    lines = []
    lines.append("\\begin{table}[htbp]")
    lines.append("\\centering")
    lines.append("\\caption{Experiment results (PENDING_RUN = no verified run)}")
    lines.append("\\begin{tabular}{lllrrrrrrrrr}")
    lines.append("\\hline")
    lines.append("Source & Method & Cond & Pred & Unique & Matched & P & R & F1 & Dup & Tokens & Cost \\\\")
    lines.append("\\hline")
    for r in list(rows) + pending:
        cells = [
            r["source"], r["method"], r.get("condition", ""),
            _tex_value(r["total_pred"]), _tex_value(r["unique_pred"]), _tex_value(r["matched"]),
            _tex_value(r["precision"]), _tex_value(r["recall"]), _tex_value(r["f1"]),
            _tex_value(r["duplicate_rate"]), _tex_value(r["total_tokens"]), _tex_value(r["total_cost_usd"]),
        ]
        lines.append(" & ".join(str(c) for c in cells) + " \\\\")
    lines.append("\\hline")
    lines.append("\\end{tabular}")
    lines.append("\\end{table}")
    lines.append("")
    return "\n".join(lines)


def _plot_coverage_curve(results: List[Dict[str, Any]], path: Path) -> None:
    plt = _import_matplotlib()
    if plt is None:
        return
    fig, ax = plt.subplots()
    drew = False
    for idx, result in enumerate(results):
        metrics = _result_metrics(result)
        curve = metrics.get("coverage_curve", []) if isinstance(metrics, dict) else []
        if not curve:
            continue
        xs = [entry.get("k", i + 1) if isinstance(entry, dict) else (i + 1) for i, entry in enumerate(curve)]
        ys = [entry.get("recall", 0.0) if isinstance(entry, dict) else 0.0 for entry in curve]
        ax.plot(xs, ys, marker="o", label=_result_method(result, idx))
        drew = True
    ax.set_xlabel("k")
    ax.set_ylabel("Recall")
    ax.set_title("Coverage curve")
    if drew:
        ax.legend()
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def _plot_category_recall(results: List[Dict[str, Any]], path: Path) -> None:
    plt = _import_matplotlib()
    if plt is None:
        return
    import numpy as np

    categories: List[str] = []
    for result in results:
        metrics = _result_metrics(result)
        cr = metrics.get("category_recall", {}) if isinstance(metrics, dict) else {}
        if isinstance(cr, dict):
            for cat in cr.keys():
                if cat not in categories:
                    categories.append(cat)
    categories = sorted(categories)
    fig, ax = plt.subplots(figsize=(max(8, len(categories) * 0.8) if categories else 8, 5))
    if categories and results:
        x = np.arange(len(categories))
        width = 0.8 / max(1, len(results))
        for idx, result in enumerate(results):
            metrics = _result_metrics(result)
            cr = metrics.get("category_recall", {}) if isinstance(metrics, dict) else {}
            cr = cr if isinstance(cr, dict) else {}
            vals = [float(cr.get(cat, 0.0)) for cat in categories]
            ax.bar(x + idx * width, vals, width, label=_result_method(result, idx))
        ax.set_xticks(x + (len(results) - 1) * width / 2.0)
        ax.set_xticklabels(categories, rotation=45, ha="right")
    ax.set_ylabel("Recall")
    ax.set_title("Category recall")
    ax.set_ylim(0.0, 1.05)
    handles, _labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend()
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def _plot_precision_recall(results: List[Dict[str, Any]], path: Path) -> None:
    plt = _import_matplotlib()
    if plt is None:
        return
    fig, ax = plt.subplots()
    for idx, result in enumerate(results):
        metrics = _result_metrics(result)
        p = _to_float(metrics.get("precision", 0.0)) if isinstance(metrics, dict) else 0.0
        r = _to_float(metrics.get("recall", 0.0)) if isinstance(metrics, dict) else 0.0
        label = _result_method(result, idx)
        ax.scatter(p, r, label=label)
        ax.annotate(label, (p, r))
    ax.set_xlabel("Precision")
    ax.set_ylabel("Recall")
    ax.set_title("Precision/recall trade-off")
    ax.set_xlim(0.0, 1.05)
    ax.set_ylim(0.0, 1.05)
    if results:
        handles, _labels = ax.get_legend_handles_labels()
        if handles:
            ax.legend()
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def _normalize_formats(formats: Any) -> Tuple[bool, bool]:
    if isinstance(formats, (list, tuple)):
        tokens = [str(x).lower().strip() for x in formats]
    else:
        tokens = [t.strip().lower() for t in str(formats).replace(",", " ").split()]
    if not tokens:
        tokens = ["all"]
    if "all" in tokens:
        return True, True
    do_md = any(t in ("md", "markdown") for t in tokens)
    do_tex = any(t in ("tex", "latex", "latex") for t in tokens)
    if not do_md and not do_tex:
        # default to all if unrecognized
        return True, True
    return do_md, do_tex


def generate_paper_artifacts(
    results_dir: Any = None,
    output_dir: Any = None,
    figures_dir: Any = None,
    tables_dir: Any = None,
    no_plots: bool = False,
    formats: Any = "all",
    **kwargs: Any,
) -> Dict[str, Any]:
    # resolve aliases from kwargs
    if results_dir is None:
        results_dir = kwargs.pop("results", None)
    if results_dir is None:
        results_dir = kwargs.pop("results_dir", None)
    if results_dir is None:
        results_dir = kwargs.pop("input_dir", None)
    if results_dir is None:
        results_dir = kwargs.pop("inputs", None)

    if figures_dir is None:
        figures_dir = output_dir
    if figures_dir is None:
        figures_dir = kwargs.pop("figures", None)
    if figures_dir is None:
        figures_dir = kwargs.pop("out_dir", None)
    if figures_dir is None:
        figures_dir = kwargs.pop("output", None)

    if tables_dir is None:
        tables_dir = kwargs.pop("tables", None)
    if tables_dir is None:
        tables_dir = kwargs.pop("tables_dir", None)

    if results_dir is None:
        results_dir = ROOT / "results"
    if figures_dir is None:
        figures_dir = ROOT / "results" / "figures"
    if tables_dir is None:
        tables_dir = ROOT / "results" / "tables"

    results_dir = Path(results_dir)
    figures_dir = Path(figures_dir)
    tables_dir = Path(tables_dir)

    if not results_dir.is_absolute() and not results_dir.exists():
        cand = ROOT / results_dir
        if cand.exists():
            results_dir = cand
    if not figures_dir.is_absolute():
        # keep relative as given (tests pass tmp paths)
        pass
    if not tables_dir.is_absolute():
        pass

    figures_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    records = _collect_records(results_dir)
    rows = [_metrics_row(r) for r in records]
    pending = pending_rows(rows)
    runlog_hash = _runlog_hash()

    plot_results = [{"method": r["raw"] and _result_method(r["raw"], r.get("index", 0)) or "", "metrics": _result_metrics(r["raw"])} for r in records]
    # ensure method key present
    for rec, pr in zip(records, plot_results):
        pr["method"] = _result_method(rec["raw"], rec.get("index", 0))

    do_md, do_tex = _normalize_formats(formats)

    md_text = _render_markdown(rows, pending, runlog_hash)
    tex_text = _render_latex(rows, pending)

    written_tables: List[Path] = []
    target_dirs = []
    for d in (figures_dir, tables_dir):
        if d not in target_dirs:
            target_dirs.append(d)
    # resolve uniqueness by resolved path
    uniq_dirs = []
    seen = set()
    for d in target_dirs:
        try:
            key = str(d.resolve())
        except OSError:
            key = str(d)
        if key in seen:
            continue
        seen.add(key)
        uniq_dirs.append(d)

    for d in uniq_dirs:
        d.mkdir(parents=True, exist_ok=True)
        if do_md:
            (d / "summary.md").write_text(md_text, encoding="utf-8")
            (d / "results.md").write_text(md_text, encoding="utf-8")
            written_tables.extend([d / "summary.md", d / "results.md"])
        if do_tex:
            (d / "summary.tex").write_text(tex_text, encoding="utf-8")
            (d / "results.tex").write_text(tex_text, encoding="utf-8")
            written_tables.extend([d / "summary.tex", d / "results.tex"])

    # Figures only for reportable records: an empty plot is a claim of a flat result.
    if not no_plots and records:
        _plot_coverage_curve(plot_results, figures_dir / "coverage_curve.png")
        _plot_category_recall(plot_results, figures_dir / "category_recall.png")
        _plot_precision_recall(plot_results, figures_dir / "precision_recall.png")

    return {
        "results_dir": str(results_dir),
        "figures_dir": str(figures_dir),
        "tables_dir": str(tables_dir),
        "records": len(records),
        "rows": rows,
        "pending": pending,
        "runlog_hash": runlog_hash,
        "files": [str(p) for p in written_tables],
    }


# Aliases
generate_artifacts = generate_paper_artifacts
run = generate_paper_artifacts


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate paper artifacts from experiment results.")
    parser.add_argument("--results-dir", dest="results_dir", default=str(ROOT / "results"))
    parser.add_argument("--output-dir", dest="figures_dir", default=None)
    parser.add_argument("--figures-dir", dest="figures_dir", default=None)
    parser.add_argument("--tables-dir", dest="tables_dir", default=None)
    parser.add_argument("--no-plots", dest="no_plots", action="store_true")
    parser.add_argument("--formats", dest="formats", default="all")
    return parser


def main(argv: Any = None) -> int:
    args = _build_parser().parse_args(argv)
    figures_dir = args.figures_dir
    if figures_dir is None:
        figures_dir = ROOT / "results" / "figures"
    tables_dir = args.tables_dir
    if tables_dir is None:
        tables_dir = ROOT / "results" / "tables"
    # If user provided --output-dir/--figures-dir relative? keep as is.
    try:
        generate_paper_artifacts(
            results_dir=args.results_dir,
            figures_dir=figures_dir,
            tables_dir=tables_dir,
            no_plots=args.no_plots,
            formats=args.formats,
        )
    except Exception as exc:
        print(f"generate_paper_artifacts failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
