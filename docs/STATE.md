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
| T0-JUDGE | Judge LLM a batch con cache dedicata `(candidate_hash, gt_hash, judge_model)`, prompt versionato, controlli Oracle/Null | DONE | `src/evaluation/judge.py`; `prompts/judge_v1.txt`; `tests/test_matching.py` |
| T0-M | Baseline embedding, 40 match CSV e Cohen's kappa (richiede ground truth verificata e adjudication umana) | OPEN | `results/judge_adjudication_40.csv` |
| T0-VALIDITY | Controlli ORACLE / NULL / DUP / SHUFFLE / STRICTNESS / MEMORIZATION | OPEN | `tests/validity/` |
| T0-PREC | Campione manuale di validità (≥60 minacce stratificate) + IC | OPEN | `results/adjudication_sample.csv` |
| T1-CLIENT | llm_client: usage/costo, retry+backoff, timeout 120 s, cache atomica, budget guard, riparazione JSON | DONE | `src/models/llm_client.py`; `tests/test_llm_client.py`; `configs/models.yaml` |
| T1-RUNNER | Runner a griglia da config, `--max-workers`, checkpoint atomico, `--resume`, manifest, `BUDGET_TOKENS`, `scripts/estimate_budget.py` | DONE | `scripts/estimate_budget.py`; `experiments/run_grid.py`; `tests/test_run_grid.py` |
| T1-PROV | Ogni risultato porta `provider`, `model`, `mock`, `ground_truth_verified`, `git_sha`, `config_hash`, `prompt_hash`, `token_usage` | DONE | `experiments/common.py`; `experiments/run_grid.py` |
| T2-PROMPTS | Prompt C0–C8 realmente distinti, uno per condizione, + test di distinzione | DONE | `prompts/*.txt`; `tests/test_prompts.py` |
| T2-REGISTRY | `CONDITION_REGISTRY` dichiarativo con stage componibili (`Decompose`, `AttackTree`, `Critic`, `AtomicDedup`, `Verify`) | DONE | `src/core/registry.py`; `src/core/pipeline.py`; `tests/test_registry.py` |
| T1-SMOKE | Smoke Adaption: parser tollerante, p50/p95, token reali, costo solo da file prezzi, budget, redazione chiave, server locale nei test | DONE | `tools/smoke_adaption.py`; `tests/test_smoke_adaption.py` |
| T3-RUNS | Griglia P0–P7 (richiede chiavi e budget approvati) | BLOCKED(H3) | — |
| T4-PREREG | `docs/PREREG.md` con H1–H3, metriche primarie, regole di decisione, prima di ogni run a pagamento | DONE | `docs/PREREG.md`; `docs/RUNLOG.md` |
| T5-PAPER | Artefatti paper solo da record verificati (`mock: false`, `ground_truth_verified: true`), `PENDING_RUN` su ogni cella senza run, nessuna figura vuota | DONE | `scripts/generate_paper_artifacts.py`; `paper/submission_writeup.md`; `tests/test_paper_artifacts.py`; `tests/test_submission_writeup.py` |
| T5-REPORT | `results/REPORT.md` con registro claim → file → hash, e test che verifica i numeri del paper | OPEN | `results/REPORT.md`; `tests/test_claims_register.py` |
| T5-CONTROLS | Mapping controlli SL5 → vettori, solo da file fornito dall'umano | BLOCKED(H1) | — |

## Prossimo task

`T5-REPORT`: senza ground truth verificata (H1) e senza run giudicati non esistono claim da
registrare. Il task resta OPEN per scelta: un register vuoto non e' un risultato.

Pipeline, registry, judge a batch, runner a griglia con checkpoint/resume e client robusto sono
implementati e testati offline. Cio' che manca e' solo l'input umano: H1 (fonte RAND) e H3/H4
(chiavi e budget).

## Stato reale della ground truth (importante)

`data/rand_vectors/rand_38.json` **non è ground truth**: è un set di ipotesi non verificate
(`verified: false`, `page: null`, `source_quote: null`, `description: null`, `capability: null`).
Nessuna metrica calcolata su questo file può finire in `paper/` o in `results/REPORT.md`.
Serve H1 (`data/source/rand_table5_1.txt`) per la codifica vera.

## Dubbi / debito tecnico dichiarato

- Il judge e' implementato e testato, ma con la ground truth non verificata i suoi verdetti non
  misurano nulla di riportabile: restano un esercizio di pipeline. `paper/` deve continuare a
  mostrare `PENDING_RUN`.
- `run_grid` in mock usa un judge mock che non produce verdetti (il mock non emette JSON di
  giudizio): le metriche mock valgono 0 e servono solo a testare il flusso, non a misurare.
- `data/rand_vectors/rand_38.json`: il campo extra `capability_level` è stato rimosso (non era nello
  schema v5 §4 e il suo valore non aveva fonte).
- `configs/*.yaml` contengono JSON (valido come YAML, ma il formato va deciso una volta sola).
- `data/system_description/notional_dc.md` contiene una stringa corrotta (`Flussi`): innocua per il
  codice, da sistemare quando la system description diventa un asse sperimentale (P5).
- Nessuna run a pagamento è stata fatta: non esistono numeri sperimentali da riportare.
