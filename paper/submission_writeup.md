# CoverageBench-SL5: Measuring LLM Threat-Model Coverage on a Notional Frontier-AI Data Centre

## Abstract

CoverageBench-SL5 is a reproducible harness for measuring how well LLM-based
threat-modelling methods cover a fixed set of 38 RAND attack vectors (RAND-38)
on a notional frontier-AI data centre, under an SL5 control baseline and a
nation-state attacker profile. This version delivers the measurement
infrastructure: a declarative condition registry (C0-C8), a batch LLM judge
with a dedicated verdict cache, a resumable concurrent grid runner, an atomic
response cache with retry/backoff, and a truth gate that refuses fabricated
provenance.

No verified measurement exists yet. The ground truth is an unverified
hypothesis set (the RAND source text is not in the repository), and no judged,
non-mock run has been executed. Every numeric cell in this paper is therefore
`PENDING_RUN`; no coverage, precision or cost figure is reported, estimated or
implied.

## Research Gap

Threat-modelling evaluations often rely on ad-hoc scenario lists, inconsistent
metrics, or live LLM calls that are hard to reproduce and expensive to repeat.
There is a lack of a small, auditable benchmark that (i) fixes the ground-truth
attack space, (ii) scores coverage with an explicit judge rather than string
matching, and (iii) can run a multi-model grid without corrupting data or
silently re-paying for completed work. CoverageBench-SL5 addresses the
infrastructure half of that gap; the empirical half is `PENDING_RUN` until the
ground truth is verified and a run is judged.

## Hypotheses (H1-H3)

Pre-registered in `docs/PREREG.md` before any paid run:

- **H1 (coverage):** `recall(C6) > recall(C0)` on the same model, system and
  seed. Status: `PENDING_RUN` (not tested).
- **H2 (difficult categories):** C6 improves recall over C0 on *Physical*,
  *Insider* and *Supply Chain* vectors. Status: `PENDING_RUN` (not tested).
- **H3 (duplication):** `duplicate_rate(C4) > duplicate_rate(C6)`. Status:
  `PENDING_RUN` (not tested).

No hypothesis is promoted to a claim without a judged run on verified ground
truth, a bootstrap interval and a paired permutation test.

## Ground Truth: RAND-38 & SL5

`data/rand_vectors/rand_38.json` currently holds 38 records with
`verified: false`, `page: null`, `source_quote: null`, `description: null` and
`capability: null`. They preserve category, asset and prerequisite hypotheses so
the pipeline can be exercised, but they are not ground truth and no metric
computed against them is reportable. `tools/audit.py` rejects any non-null
provenance on an unverified record and any value repeated across all records.

SL5 control identifiers are not in this repository; the verifier does not
require them and no control code is invented. When the human supplies
`data/source/rand_table5_1.txt`, task `T0-GT` can code pages, quotes and
descriptions, and only then can coverage be measured.

## Method: Multi-Agent Pipeline

Conditions are declarative stage lists in `src/core/registry.py`:

| Condition | Stages |
|---|---|
| C0 | generate |
| C1 | decompose |
| C2 | decompose, critic |
| C3 | decompose, attack-tree |
| C4 | attack-tree, critic |
| C5 | decompose, attack-tree, critic |
| C6 | decompose, attack-tree, critic, atomic-dedup, verify |
| C7 | decompose, attack-tree, critic, atomic-dedup |
| C8 | decompose, attack-tree, critic, atomic-dedup, critic, verify |

Each condition has its own prompt file (`prompts/c0.txt` ... `prompts/c8.txt`),
so the conditions differ in instruction, not only in orchestration.

Matching is judge-only: `src/evaluation/judge.py` sends every candidate and the
whole ground truth in one request, returns candidate-to-vector verdicts, and
caches them under `(candidate_hash, gt_hash, judge_model, prompt_hash)`. There is
no comparison of vector identifiers and no lexical similarity; the audit treats
either as a hard failure. Scoring a run costs one judge call, not one per pair.

Execution: `experiments/run_grid.py` runs conditions x models x seeds x systems
in a bounded worker pool, appends each finished job to
`results/checkpoints/<grid_id>.jsonl`, resumes without re-paying completed
tuples, and stamps every record with `git_sha`, `config_hash`, `prompt_hash`,
`schema_version`, real token usage and a cost only when prices are known.

## Results and Ablations

`PENDING_RUN`.

| Condition | Vector recall | Precision | F1 | Duplicate rate | Cost / vector |
|---|---|---|---|---|---|
| C0 | PENDING_RUN | PENDING_RUN | PENDING_RUN | PENDING_RUN | PENDING_RUN |
| C4 | PENDING_RUN | PENDING_RUN | PENDING_RUN | PENDING_RUN | PENDING_RUN |
| C6 | PENDING_RUN | PENDING_RUN | PENDING_RUN | PENDING_RUN | PENDING_RUN |

Tables and figures are generated only from verified, non-mock records in
`results/`:

```bash
python experiments/run_grid.py --config configs/experiment.yaml --resume
python scripts/generate_paper_artifacts.py
```

With no reportable record, the generator emits the `PENDING_RUN` table above and
no figures, because an empty plot would read as a measured flat result. Mock
runs are excluded from paper tables by construction.

## Limitations

- The ground truth is unverified; every coverage number is `PENDING_RUN`.
- No live run has been executed, so no latency, token or cost figure exists.
- The mock provider cannot imitate RAND categories or produce judge verdicts;
  it exercises plumbing only and its metrics are zero.
- Judge-based matching is only as good as the judge; oracle and null controls
  (`recall >= 0.95`, `recall <= 0.05`) and 40 human-adjudicated matches
  (Cohen's kappa) are required before any judged result is cited. Status:
  `PENDING_RUN`.
- Prices are supplied by the operator; without them cost is `null`, never a
  guess.

## Infohazard Safety

All content is notional. The data-centre description, attack vectors and
controls are synthetic, contain no operational detail of real facilities, no
targeting information and no actionable offensive instruction. Experiments are
offline by default; no output is published before review.
