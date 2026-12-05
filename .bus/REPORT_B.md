# REPORT_B — Ciclo 8 (T0-A: gate di verità + de-fabrication)

## Cosa è stato fatto

Il repo era arrivato al Ciclo 7 con il bug che knowledge.md §1.1 vieta esplicitamente:
38 vettori con `page: 42`, `description` generata dal template
`Adversary attempts to <title> against the <asset>.`, `capability: ["OC1","OC2"]`
costante su tutti i record, `provenance` costante, nessun `verified`, nessun
`source_quote`. In più: fallback silenzioso a mock in `run_live.py`, tassonomia di
controlli SL5 inventata in `control_mapper.py`, mock che emetteva codici SL5, verifier che
**pretendeva** un codice di controllo (quindi forcing l'invenzione), e nessun gate.

File toccati:

- `knowledge.md` (nuovo) — contesto permanente v5.
- `docs/STATE.md` (nuovo) — task board, parsata dal gate; ground truth marcata BLOCKED(H1).
- `tools/audit.py` (nuovo) — il gate. 15 check HARD + 10 check legati ai task.
- `tools/defabricate_rand38.py` (nuovo) — migrazione idempotente e riproducibile.
- `data/rand_vectors/rand_38.json` — `page`/`source_quote`/`description`/`capability` → `null`,
  `verified: false`, `provenance` esplicito, `status: unverified_hypothesis`.
- `data/rand_vectors/PROVENANCE.md` (nuovo) — cosa è ignoto e perché.
- `data/rand_vectors/uncertain_vectors.md` — rimosso (tabella a 38 righe identiche).
- `experiments/run_live.py` — `MissingCredentialError`, nessun downgrade a mock.
- `src/models/control_mapper.py` — via la tassonomia inventata.
- `src/models/llm_client.py` — mock neutro (niente categorie RAND, niente codici SL5, `mock: true`),
  endpoint locale solo http(s), timeout 120 s, errori espliciti senza chiave.
- `src/models/verifier.py` — verifica prerequisiti e coerenza, non pretende più controlli.
- `tests/`: `test_audit.py` (nuovo, riproduce il bug `page: 42`), `test_rand_vectors_schema.py`
  riscritto (vieta placeholder), `test_run_live.py`, `test_verifier.py`,
  `test_control_mapper.py`, `test_llm_client.py` aggiornati — tutti **rafforzati**, nessuno indebolito.
- `.gitignore` — `results/`, `cache/`, `data/source/`, `.env`; rimosso `results/.gitkeep` dall'indice.
- `README.md` — dichiara lo stato reale (nessun numero misurato, ground truth non verificata).

## Output di `python tools/audit.py` (integrale)

```
PASS: root exists
PASS: context files present - missing=[] too_small=[]
PASS: STATE.md task table parsed - 15 tasks
PASS: DONE tasks backed by existing evidence
PASS: ground truth readable - 38 records
PASS: no invented provenance in ground truth
PASS: no constant value across records
PASS: verified vectors traceable to source - none verified yet (data\source\rand_table5_1.txt present=False)
PASS: no invented SL5 control codes
PASS: no templated data tables
PASS: no ground truth in generation/critic
PASS: no credentials in tracked files
PASS: gitignore covers results/cache/data/source - missing=[] tracked=[]
PASS: results carry provenance, mock never cited
PASS: live run without key fails closed
BLOCKED (declared): ground truth verified against rand_table5_1.txt - 0/38 verified
OPEN VIOLATION (declared, task T0-M): matching is judge-based, no id/Jaccard - token Jaccard matching, no LLM judge
OPEN VIOLATION (declared, task T0-VALIDITY): validity controls present - files=[]
OPEN VIOLATION (declared, task T0-PREC): human adjudication sample exists - results/adjudication_sample.csv
OPEN VIOLATION (declared, task T1-CLIENT): llm_client has cache/retry/timeout/usage - missing=['cache', 'retry', 'usage']
OPEN VIOLATION (declared, task T1-RUNNER): grid runner + budget guard - missing=['scripts/estimate_budget.py', 'experiments/run_grid.py', 'BUDGET_TOKENS']
OPEN VIOLATION (declared, task T1-PROV): results carry provider/model/mock/ground_truth_verified
OPEN VIOLATION (declared, task T2-PROMPTS): condition prompts C0-C8 present - files=[]
OPEN VIOLATION (declared, task T4-PREREG): PREREG exists - docs/PREREG.md
OPEN VIOLATION (declared, task T5-REPORT): REPORT.md with claim register + verification test - report=False test=False
------------------------------------------------------------------------------
summary: PASS=15 FAIL=0 OPEN=9 BLOCKED=1
RESULT: PASS (with 9 declared open task(s))
```

`python -m pytest -q` → `144 passed`, exit 0.

## Token spesi

Non tracciati (sessione Freebuff; i token dell'agente non sono i token dell'esperimento).

## Dubbi / prossimo passo

- `T0-M` è il prossimo task non bloccato: judge a batch e rimozione del match per id/Jaccard.
  Non ha senso farlo prima di `docs/PREREG.md`? No: il judge è infrastruttura di misura, va
  prima; il PREREG va prima delle *run a pagamento*, non prima del codice.
- La ground truth resta inutilizzabile finché H1 non arriva: qualsiasi run ora produrrebbe
  numeri su ipotesi, non su RAND.
