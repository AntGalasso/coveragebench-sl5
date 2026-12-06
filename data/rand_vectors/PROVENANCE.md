# Provenance of `rand_38.json`

## Status: NOT ground truth

Every record in `rand_38.json` carries `verified: false`. Nothing in this file has
been checked against the RAND source document, because the source document is not
in this repository.

| Field | State | Why |
|---|---|---|
| `page` | `null` | The RAND PDF is not available here. An earlier cycle wrote `42` on all 38 records; that value was invented and has been removed. |
| `source_quote` | `null` | No quote can be taken from a file we do not have. |
| `description` | `null` | The earlier value was produced by the template `Adversary attempts to <title> against the <asset>.`; that is not a paraphrase of the source, so it was removed rather than dressed up. |
| `capability` | `null` | The earlier value was the constant `["OC1","OC2"]` on every record. |
| `provenance` | `"unverified — awaiting data/source/rand_table5_1.txt (H1)"` | Explicit marker, never a citation. |
| `id`, `category`, `title`, `asset`, `prerequisites`, `in_scope` | kept | **Hypotheses**, not source values. They exist so the pipeline and its tests can run. |
| `capability_level` | removed | Extra field, not in the v5 schema; its value had no source. |
| `sl5_controls` | `[]` | SL5 control identifiers are not in this repository and must not be invented. |

## What unblocks real ground truth (H1)

Place the text of RAND Table 5.1 (RRA2849-1) at `data/source/rand_table5_1.txt`
(gitignored, local only). Then task `T0-GT` in `docs/STATE.md` can be executed:

- each vector gets `description` as an original paraphrase,
- `page` and `source_quote` (≤15 words) copied from the file,
- `verified: true` only for vectors whose quote can be found in the file with `grep`,
- `in_scope` + `scope_reason` coded explicitly,
- a second, separate session re-codes the file (double coding); disagreements go to
  `data/rand_vectors/coding_disagreements.md` and are never resolved silently.

`tools/audit.py` refuses any record that is `verified: true` while the source file is
absent, any non-null `page` on an unverified record, and any value repeated across
all records.

## How the fabrication was removed

`python tools/defabricate_rand38.py` (idempotent). The tool exists so the removal is
reproducible and auditable instead of being an unexplained diff.
