# CoverageBench-SL5

A reproducible benchmark for measuring LLM threat-model coverage against 38 RAND attack
vectors ("Securing AI Model Weights", RRA2849-1) on a **notional** frontier-AI data centre,
against a nation-state attacker.

## Current state (read this first)

- **The ground truth is not verified.** `data/rand_vectors/rand_38.json` is an
  explicitly-labelled hypothesis set: `verified: false`, with `page`, `source_quote`,
  `description` and `capability` all `null`. See `data/rand_vectors/PROVENANCE.md`.
  It is **not** RAND ground truth and no metric computed on it may be reported.
- Real ground truth needs the human to supply `data/source/rand_table5_1.txt`
  (knowledge.md, H1). Task `T0-GT` is blocked until then.
- **No paid run has been executed.** There are no experimental numbers in this repository.
  Nothing in `paper/` is a measured result.
- The matching layer (`src/evaluation/matching.py`) still uses id/Jaccard matching, which
  knowledge.md §5.1 forbids. It is declared as an open violation in `docs/STATE.md` (`T0-M`).

## The gate

`tools/audit.py` is the truth gate — not `pytest`.

```bash
python tools/audit.py          # exit 0 = no hard violation
pytest -q
```

It fails on: fabricated provenance (a non-null `page`/`source_quote` on an unverified
vector, a description generated from a template, a value repeated on every record),
invented SL5 control codes, a live run that silently falls back to mock, credentials in
files, results that do not carry `provider`/`model`/`mock`, ground truth leaking into the
generator/critic, and tasks marked `DONE` in `docs/STATE.md` whose evidence does not exist.
Checks tied to a task that is still `OPEN`/`BLOCKED` are printed on every run as
`OPEN VIOLATION (declared, task X)` and become fatal the moment the task is marked `DONE`.

## Setup

```bash
pip install -r requirements.txt   # pytest, numpy, matplotlib
```

Python >= 3.10.

## Commands

```bash
python tools/audit.py                                   # truth gate
pytest -q                                               # test suite
python experiments/run_pipeline.py --mock --no-plots     # deterministic mock run
python experiments/run_all.py --mock --no-plots
python tools/defabricate_rand38.py --check               # provenance migration is idempotent
```

A run with `--provider openai|anthropic` and no key in the environment **fails**
(`MissingCredentialError`); it never downgrades to mock. Only an explicit `--mock` produces
mock output, and mock threats carry `mock: true`.

## Layout

```
knowledge.md              permanent project context (metaprompt v5)
docs/STATE.md             task board parsed by the gate
tools/audit.py            truth gate
data/rand_vectors/        vector schema (currently unverified hypotheses)
data/system_description/  notional system description
src/core/                 threat graph, attack tree, dedup
src/models/               llm client, generator, critic, verifier, control mapper
src/evaluation/           matching, metrics, statistics
experiments/              runners
scripts/                  paper artifact generation
```

## Infohazard

Everything here is notional: no operational detail about real facilities, no targeting
information. Results containing generated attack paths stay local until the sprint review.
Commits are local only; nothing is pushed from this repository.
