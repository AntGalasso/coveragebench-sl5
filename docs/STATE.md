# STATE — CoverageBench-SL5

Ultimo aggiornamento: Cycle 8 (2026-12-05). Ruolo: BUILDER. Gate di verità: `python tools/audit.py`.
Commit di riferimento del Ciclo 8: `d9876e6`.

## Come leggere questo file

La tabella task usa il formato `| ID | Titolo | Stato | Evidenza |`. Stati ammessi:
`DONE`, `OPEN`, `IN_PROGRESS`, `BLOCKED(H#)`.

`tools/audit.py` parsa questa tabella:

- per ogni riga `DONE` verifica che **tutti** i path fra backtick esistano (e che gli eventuali commit citati esistano in `git log`);
- per ogni task con un check associato, se il check fallisce **e** il task è `DONE`, audit esce con 1;
- se il check fallisce e il task è `OPEN`/`BLOCKED`, la violazione viene stampata come
  `OPEN VIOLATION (declared, task X)` a ogni run: non può sparire in silenzio e diventa fatale
  appena qualcuno marca il task `DONE` senza averlo risolto.

## Task

| ID | Titolo | Stato | Evidenza |
|---|---|---|---|
| T0-AUDIT | Gate di verità `tools/audit.py` con self-test che riproduce il bug `page: 42` | DONE | `tools/audit.py`; `tests/test_audit.py` |
| T0-IDLEAK | Matching senza confronto di `id` né similarità lessicale; check HARD `id-leak`; test negativo su 38 minacce con id V001–V038 | DONE | `src/evaluation/matching.py`; `tools/audit.py`; `tests/test_matching.py` |
| T0-DEFAB | De-fabrication RAND-38: `page: 42`, descrizioni a template, `["OC1","OC2"]` costante rimossi | DONE | `data/rand_vectors/rand_38.json`; `data/rand_vectors/PROVENANCE.md`; `tools/defabricate_rand38.py`; `tests/test_rand_vectors_schema.py` |
| T0-MOCK | Stop fallback silenzioso a mock, stop codici SL5 inventati, verifier = prerequisiti | DONE | `experiments/run_live.py`; `tests/test_run_live.py`; `src/models/control_mapper.py`; `src/models/llm_client.py`; `src/models/verifier.py`; `tests/test_verifier.py`; `tests/test_control_mapper.py`; `tests/test_llm_client.py` |
| T0-GT | Ground truth dei 38 vettori RAND derivata da `data/source/rand_table5_1.txt` (page + source_quote + verified) | BLOCKED(H1) | `data/source/rand_table5_1.txt` |
| T0-M | Judge LLM a batch, rimozione match per id/Jaccard, baseline embedding, 40 match CSV, Cohen's kappa | OPEN | `prompts/judge_v1.txt`; `src/evaluation/judge.py` |
| T0-VALIDITY | Controlli ORACLE / NULL / DUP / SHUFFLE / STRICTNESS / MEMORIZATION | OPEN | `tests/validity/` |
| T0-PREC | Campione manuale di validità (≥60 minacce stratificate) + IC | OPEN | `results/adjudication_sample.csv` |
| T1-CLIENT | llm_client: usage/costo, retry+backoff, timeout 120 s, cache atomica, budget guard, riparazione JSON | DONE | `src/models/llm_client.py`; `tests/test_llm_client.py`; `configs/models.yaml` |
| T1-RUNNER | Runner a griglia da config, resume, manifest, `BUDGET_TOKENS`, `scripts/estimate_budget.py` | OPEN | `scripts/estimate_budget.py`; `experiments/run_grid.py` |
| T1-PROV | Ogni risultato porta `provider`, `model`, `mock`, `ground_truth_verified` | OPEN | `experiments/common.py` |
| T2-PROMPTS | Prompt C0–C8 realmente distinti, uno per condizione, + test di distinzione | OPEN | `prompts/` |
| T1-SMOKE | Smoke Adaption: parser tollerante, p50/p95, token reali, costo solo da file prezzi, budget, redazione chiave, server locale nei test | DONE | `tools/smoke_adaption.py`; `tests/test_smoke_adaption.py` |
| T3-RUNS | Griglia P0–P7 (richiede chiavi e budget approvati) | BLOCKED(H3) | — |
| T4-PREREG | `docs/PREREG.md` con H1–H3, metriche primarie, regole di decisione, prima di ogni run a pagamento | DONE | `docs/PREREG.md`; `docs/RUNLOG.md` |
| T5-REPORT | `results/REPORT.md` con registro claim → file → hash, e test che verifica i numeri del paper | OPEN | `results/REPORT.md`; `tests/test_claims_register.py` |
| T5-CONTROLS | Mapping controlli SL5 → vettori, solo da file fornito dall'umano | BLOCKED(H1) | — |

## Prossimo task

`T0-M` (judge a batch). Dipende da `T1-CLIENT` solo per la parte cache/usage: il judge può
essere implementato e testato con client mockato, la cache si aggancia dopo.

## Stato reale della ground truth (importante)

`data/rand_vectors/rand_38.json` **non è ground truth**: è un set di ipotesi non verificate
(`verified: false`, `page: null`, `source_quote: null`, `description: null`, `capability: null`).
Nessuna metrica calcolata su questo file può finire in `paper/` o in `results/REPORT.md`.
Serve H1 (`data/source/rand_table5_1.txt`) per la codifica vera.

## Dubbi / debito tecnico dichiarato

- `src/evaluation/matching.py` non confronta più `id` né token, ma **non ha ancora un judge**: con
  `judge=None` non produce alcun match. Il batch LLM judge arriva in T0-M; fino ad allora ogni
  metrica di coverage vale 0 per costruzione e non è riportabile.
- `data/rand_vectors/rand_38.json`: il campo extra `capability_level` è stato rimosso (non era nello
  schema v5 §4 e il suo valore non aveva fonte).
- `configs/*.yaml` contengono JSON (valido come YAML, ma il formato va deciso una volta sola).
- `data/system_description/notional_dc.md` contiene una stringa corrotta (`Flussi`): innocua per il
  codice, da sistemare quando la system description diventa un asse sperimentale (P5).
- Nessuna run a pagamento è stata fatta: non esistono numeri sperimentali da riportare.
