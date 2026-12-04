# CoverageBench-SL5: Measuring LLM Threat-Model Coverage on a Notional Frontier-AI Data Centre

## Abstract

CoverageBench-SL5 is a reproducible benchmark that measures how well
LLM-based threat-modeling methods cover a fixed set of 38 RAND attack
vectors (RAND-38) on a notional, frontier-AI data centre. The benchmark
targets the SL5 (Security Level 5) control baseline and a nation-state
attacker profile. It provides deterministic mock execution, structured
JSON/CSV outputs, and paper-ready tables and figures. All system
descriptions are notional; no operational details of real facilities are
included.

## Research Gap

Existing threat-modeling evaluations often rely on ad-hoc scenario lists,
inconsistent metrics, or live LLM calls that are hard to reproduce. There
is a lack of a small, auditable benchmark that (i) fixes the ground-truth
attack space, (ii) reports coverage-oriented metrics such as vector recall
and category recall, and (iii) supports reproducible, offline execution.
CoverageBench-SL5 addresses this gap by combining a fixed RAND-38 ground
truth, a notional SL5 system description, and deterministic experiment
runners.

## Hypotheses (H1-H3)

- **H1 (Coverage):** A multi-agent pipeline (generator + critic + dedup +
  control mapper + verifier) achieves higher vector recall and F1 than
  single-pass baseline methods (stride, attack-tree, checklist).
- **H2 (Precision trade-off):** Adding critic revision and verification
  improves precision without a proportional loss in recall, improving the
  precision/recall trade-off relative to generation alone.
- **H3 (Ablation):** Each pipeline component (critic, deduplication,
  control mapping/verification) contributes measurably to final coverage;
  removing any component degrades recall or increases duplicate rate.

## Ground Truth: RAND-38 & SL5

The ground truth consists of 38 RAND attack vectors (`data/rand_vectors/rand_38.json`),
each annotated with category, asset, prerequisites, capability level,
in-scope flag, and SL5 controls. The target system is a notional
frontier-AI data centre described in `data/system_description/notional_dc.md`.
The default attacker profile is `nation-state` (see
`configs/attacker_profiles.yaml`). Security controls are drawn from the SL5
baseline; no real facility or operational security detail is represented.

## Method: Multi-Agent Pipeline

The benchmark evaluates the following methods:

- **Baselines:** `stride`, `attack_tree`, `checklist` (single-pass
  generation).
- **Pipeline variants:** `gen_critic`, `gen_critic_dedup`, `full_pipeline`
  (generation, critic revision, deduplication, control mapping, verification).
- **Ablations:** `gen_only`, `gen_critic`, `gen_critic_dedup@t`,
  `full_pipeline@t` across dedup thresholds.

Core components (`src/`):

- `ThreatGenerator` produces candidate threats.
- `ThreatCritic` revises and refines candidates.
- `deduplicate` removes near-duplicate threats.
- `ControlMapper` maps threats to SL5 controls.
- `ThreatVerifier` filters invalid predictions.

Metrics reported per method:

- `total_pred`, `unique_pred`, `matched`
- `precision`, `recall`, `f1`
- `duplicate_rate`
- `category_recall` (per RAND category)
- `coverage_curve` (recall vs. k)
- cost summary (`total_tokens`, `total_cost_usd`)

Runners (`experiments/`) write JSON/CSV outputs; the artifact generator
(`scripts/generate_paper_artifacts.py`) produces Markdown/LaTeX tables and
PNG figures (coverage curve, category recall, precision/recall trade-off)
with the matplotlib Agg backend.

## Results and Ablations

Results are generated deterministically in mock mode (no network) and can be
reproduced with:

```bash
python experiments/run_all.py --mock --no-plots
python scripts/generate_paper_artifacts.py
```

In deterministic mock mode, predictions are generic placeholders, so
coverage metrics are zero by construction; this mode exists for
reproducibility and CI. Real provider runs (OpenAI/Anthropic/local) use the
same evaluation path and report non-trivial coverage. The pipeline and
ablation artifacts (`results/figures/`, `results/tables/`) contain the
per-method tables and plots described above; ablation rows isolate the
effect of critic, deduplication, and verification stages.

## Limitations

- Mock mode does not reflect real LLM capability; reported zero coverage is
  an artifact of placeholder generation.
- Ground truth is limited to 38 RAND vectors and a single notional system
  description; generalisation to other facilities is not claimed.
- Matching between predictions and ground truth depends on a similarity
  threshold (default 0.6) and may miss semantically equivalent phrasings.
- Cost estimates are provider/model dependent and are only meaningful for
  real runs.

## Infohazard Safety

All content in this repository is notional. The data centre description,
attack vectors, and controls are synthetic and contain no operational
details of real facilities, no targeting information, and no actionable
offensive instructions. Experiments default to a deterministic mock
provider and require no network access. No real-world exploitation guidance
is provided; the benchmark is intended for defensive coverage measurement
only.
