# CoverageBench-SL5

CoverageBench-SL5 is a reproducible benchmark for measuring LLM threat-model coverage against 38 RAND attack vectors on a notional frontier-AI data centre.

## Prerequisites

- Python >= 3.10
- numpy >= 1.24
- pytest >= 7.0
- matplotlib >= 3.7 (optional, for plots)

Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

Run tests:

```bash
pytest -q
```

Run individual experiments (mock, deterministic, no network):

```bash
python experiments/run_baseline.py --mock --no-plots
python experiments/run_pipeline.py --mock --no-plots
python experiments/run_ablation.py --mock --no-plots
```

Run all experiments:

```bash
python experiments/run_all.py --mock --no-plots
```

## Expected outputs

Results are written to `results/` (or the directory given by `--output-dir`):

- `baseline_results.json`, `baseline_summary.csv`
- `pipeline_results.json`, `pipeline_summary.csv`
- `ablation_results.json`, `ablation_summary.csv`
- `coverage_curve.png`, `category_recall.png`, `precision_recall.png`
- `run_all_summary.json` (when using `run_all.py`)

Each runner also creates `baseline/`, `pipeline/`, `ablation/` subdirectories when invoked through `run_all.py`.

## Infohazard note

All system descriptions are notional. Only local commits are used; no remote push is performed. Experiments default to a deterministic mock provider and require no network access.