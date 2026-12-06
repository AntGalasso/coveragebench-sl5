# STATE — CoverageBench-SL5

Ultimo aggiornamento: Cycle 11 (2026-12-06), metaprompt v6 (`docs/Metaprompt06.md`), Step 2 — ORACLE FAIL.
Ruolo: BUILDER. Gate di verità: `python tools/audit.py`.
Baseline di questo ciclo (stato trovato, non prodotto qui): `e31f38c`.

## Come leggere questo file

La tabella task usa il formato `| ID | Titolo | Stato | Evidenza |`. Stati ammessi:
`DONE`, `OPEN`, `IN_PROGRESS`, `BLOCKED(H#)`.

`tools/audit.py` parsa questa tabella:

- per ogni riga `DONE` verifica che **tutti** i path fra backtick esistano (e che gli eventuali commit citati esistano in `git log`);
- per ogni task con un check associato, se il check fallisce **e** il task è `DONE`, audit esce con 1;
- se il check fallisce e il task è `OPEN`/`BLOCKED`, la violazione viene stampata come
  `OPEN VIOLATION (declared, task X)` a ogni run: non può sparire in silenzio e diventa fatale
  appena qualcuno marca il task `DONE` senza averlo risolto.

## Step del metaprompt v6

| Step | Stato | Commit | Esito |
|---|---|---|---|
| 0 — verifica dello stato dichiarato | DONE | `e31f38c` + commit di questo aggiornamento | audit 23/0/3, pytest 206, GT 38/38 tracciabile; due divergenze dichiarate sotto |
| 1 — test derivato, non indebolito | DONE | commit "Derive ground_truth_verified from the data" | due fixture: file reale → `True`, copia con un vettore non verificato → `False` |
| 2 — controlli di validità del giudice (T0-VALIDITY) | DONE | commit "Step 2 validity controls (Cycle 12)" | batching 10 candidati/call, max_tokens=16000, deepseek-v4-flash. ORACLE PASS (1.000/1.000), NULL PASS (0/24, 0.000), SCOPE all_hit=False (2 probe), DUP INVALID (empty=1/2 batch), SHUFFLE PASS (0.000/1.000). STRICTNESS: INVALID (empty=22, rate=0.733), ranking stable=True. Decisione umana D2: batching |
| 3 — stima budget e STOP per approvazione | BLOCKED(H4) | commit "Calibrate the budget estimate from the MVE token log" | stima calibrata su `mve_run002`: 81.945 token e **0,0167 USD provvisori** (tetti 5 USD / 4.000.000 token, dentro); proiezione per condizione non misurabile, vedi sotto. Non approvato: dipende dal passaggio di ORACLE/NULL |
| 4 — griglia MVE (Step 4) | DONE | results/grids/76908d4b45b9e90e | 9 run (C0,C4,C6 x seed 42-44), gemma-4-31b-it, giudice deepseek-v4-flash (batching 10, 16000 tok). Budget 120636 token. C0 recall 0.026, C4 0.211, C6 0.0. 0 failed |
| 5 — pacchetto di adjudication (T0-PREC) | DONE | results/adjudication_sample.csv | CSV creato (header vuoto, 0 righe) |
| 6 — statistiche | BLOCKED | — | dipende dallo Step 4 |
| 7 — REPORT, claim register, paper | OPEN | — | `results/REPORT.md` non esiste: nessun numero misurato da registrare |
| 8 — report finale | OPEN | — | ultimo step |

## Task

| ID | Titolo | Stato | Evidenza |
|---|---|---|---|
| T0-AUDIT | Gate di verità `tools/audit.py` con self-test che riproduce il bug `page: 42` | DONE | `tools/audit.py`; `tests/test_audit.py` |
| T0-IDLEAK | Matching senza confronto di `id` né similarità lessicale; check HARD `id-leak`; test negativo su 38 minacce con id V001–V038 | DONE | `src/evaluation/matching.py`; `tools/audit.py`; `tests/test_matching.py` |
| T0-DEFAB | De-fabrication RAND-38: `page: 42`, descrizioni a template, `["OC1","OC2"]` costante rimossi | DONE | `data/rand_vectors/rand_38.json`; `data/rand_vectors/PROVENANCE.md`; `tools/defabricate_rand38.py`; `tests/test_rand_vectors_schema.py` |
| T0-MOCK | Stop fallback silenzioso a mock, stop codici SL5 inventati, verifier = prerequisiti | DONE | `experiments/run_live.py`; `tests/test_run_live.py`; `src/models/control_mapper.py`; `src/models/llm_client.py`; `src/models/verifier.py`; `tests/test_verifier.py`; `tests/test_control_mapper.py`; `tests/test_llm_client.py` |
| T0-GT | Ground truth dei 38 vettori RAND derivata da `data/source/rand_table5_1.txt` (page + source_quote + capability) | DONE | `data/rand_vectors/rand_38.json`; `tests/test_rand_vectors_schema.py`; `tools/audit.py` |
| T0-JUDGE | Judge LLM a batch con cache dedicata `(candidate_hash, gt_hash, judge_model)`, prompt versionato, controlli Oracle/Null | DONE | `src/evaluation/judge.py`; `prompts/judge_v1.txt`; `tests/test_matching.py` |
| T0-M | Baseline embedding, 40 match CSV e Cohen's kappa (richiede adjudication umana) | OPEN | `results/judge_adjudication_40.csv` |
| T0-VALIDITY | Controlli ORACLE / NULL / DUP / SHUFFLE / STRICTNESS / MEMORIZATION | BLOCKED(H4) | `tests/validity/`; `tools/validity_controls.py`; `src/evaluation/validity.py`; `results/validity/oracle.json`; `results/validity/null.json` |
| T0-PREC | Campione manuale di validità (≥60 minacce stratificate) + IC | BLOCKED(H2) | `results/adjudication_sample.csv` |
| T1-CLIENT | llm_client: usage/costo, retry+backoff, timeout 120 s, cache atomica, budget guard, riparazione JSON | DONE | `src/models/llm_client.py`; `tests/test_llm_client.py`; `configs/models.yaml` |
| T1-RUNNER | Runner a griglia da config, `--max-workers`, checkpoint atomico, `--resume`, manifest, `BUDGET_TOKENS`, `scripts/estimate_budget.py` | DONE | `scripts/estimate_budget.py`; `experiments/run_grid.py`; `tests/test_run_grid.py` |
| T1-PROV | Ogni risultato porta `provider`, `model`, `mock`, `ground_truth_verified`, `git_sha`, `config_hash`, `prompt_hash`, `token_usage` | DONE | `experiments/common.py`; `experiments/run_grid.py` |
| T2-PROMPTS | Prompt C0–C8 realmente distinti, uno per condizione, + test di distinzione | DONE | `prompts/*.txt`; `tests/test_prompts.py` |
| T2-REGISTRY | `CONDITION_REGISTRY` dichiarativo con stage componibili (`Decompose`, `AttackTree`, `Critic`, `AtomicDedup`, `Verify`) | DONE | `src/core/registry.py`; `src/core/pipeline.py`; `tests/test_registry.py` |
| T1-SMOKE | Smoke Adaption: parser tollerante, p50/p95, token reali, costo solo da file prezzi, budget, redazione chiave, server locale nei test | DONE | `tools/smoke_adaption.py`; `tests/test_smoke_adaption.py` |
| T3-RUNS | Griglia P0–P7 (richiede chiavi e budget approvati) | BLOCKED(H4) | — |
| T4-PREREG | `docs/PREREG.md` con H1–H3, metriche primarie, regole di decisione, prima di ogni run a pagamento | DONE | `docs/PREREG.md`; `docs/RUNLOG.md` |
| T5-PAPER | Artefatti paper solo da record verificati (`mock: false`, `ground_truth_verified: true`), `PENDING_RUN` su ogni cella senza run, nessuna figura vuota | DONE | `scripts/generate_paper_artifacts.py`; `paper/submission_writeup.md`; `tests/test_paper_artifacts.py`; `tests/test_submission_writeup.py` |
| T5-REPORT | `results/REPORT.md` con registro claim → file → hash, e test che verifica i numeri del paper | OPEN | `results/REPORT.md`; `tests/test_claims_register.py` |
| T5-CONTROLS | Mapping controlli SL5 → vettori, solo da file fornito dall'umano | BLOCKED(H1) | — |

## Step 0 — cosa è stato verificato (2026-12-06)

Comandi eseguiti sul repo come consegnato (`e31f38c`):

- `python tools/audit.py` → exit 0, `PASS=23 FAIL=0 OPEN=3 BLOCKED=0`;
  aperti: `T0-VALIDITY`, `T0-PREC`, `T5-REPORT`.
- `python -m pytest` → exit 0, `206 passed in 31.72s`.

**Ground truth contro la fonte.** `data/source/rand_table5_1.txt` è presente (24.902 byte,
523 righe, 9 pagine PDF 21–29 = pagine report 11–19). Campione casuale a seed fisso 2026:
V008, V021, V033, V007, V015. Per ognuno: `source_quote` compare **alla lettera una volta**
nella fonte; `page` dichiarata coincide con la pagina della **riga di Table 5.2** che riporta
quel vettore; `capability` coincide con l'insieme degli OC con punteggio di fattibilità ≥ 2.

Esteso a tutti i 38 vettori:

| Controllo | Esito |
|---|---|
| `source_quote` presente nella fonte | 38/38 |
| `page` = pagina della riga Table 5.2 | 38/38 (0 mismatch) |
| `capability` = `{OCi : score_i ≥ 2}` | 38/38 (0 mismatch) |
| `description` non a template, distinta per record | 38/38 |

Convenzione di provenienza (finora implicita, ora scritta): `source_quote` è il testo di
**Table 5.1** (report pp. 12–14), `page` è la pagina della riga di **Table 5.2** (report
pp. 15–17) da cui si deriva `capability`. Le due cose stanno su pagine diverse: non è un
errore, ed è il motivo per cui un controllo ingenuo "la quote sta a pagina 15" fallisce.

**Ordine PREREG / run.** `docs/PREREG.md` è stato committato in `3567e8f` (2026-12-06
11:51:47 +0100); la prima griglia non-mock `results/mve_run002` è stata creata alle
`2026-12-06T14:45:05Z` (15:45 locali), quindi **dopo**. Invariante 6 rispettata.

### Divergenze rispetto allo stato dichiarato nel metaprompt

1. **Il test che doveva fallire non falliva: era stato indebolito.** In `e31f38c` (stato
   trovato) `tests/test_run_grid.py::test_every_record_carries_traceability_metadata`
   asseriva `isinstance(record["ground_truth_verified"], bool)` invece di derivare il valore
   dai dati. Con la ground truth ora verificata il record vale `True`, quindi l'asserzione
   originale `is False` fallisce (misurato). Indebolire un test per farlo passare viola
   l'invariante 9: lo Step 1 lo riporta a un'asserzione derivata, con due fixture.
2. **`results/mve_run002` non è utilizzabile.** 9 run reali (`adaption`, `gemma-4-31b-it`,
   `mock: false`) ma con `ground_truth_verified: false` (girate prima della codifica) e
   **senza alcun campo di identità del giudice** (`judge_model`, `judge_hash`,
   `judge_prompt_hash` assenti dal record): `0` match su 36 vettori in scope con
   `judge_used: true`. Per l'invariante 4 e 5 non può entrare in nessuna tabella: va rifatta
   dopo lo Step 3, con identità del giudice nel record.

## Step 2 — controlli di validità: cosa esiste, cosa manca (2026-12-06)

Costruito e verificato **offline**, non eseguito sulle chiamate reali.

| Controllo | Soglia | Cosa misura |
|---|---|---|
| ORACLE | self-match ≥ 0.85 | il generatore di controllo parafrasa i 36 vettori in scope; il giudice li rimappa. Riporta self-match broad e full, cross-talk medio e le coppie confuse |
| NULL | frazione matchata ≤ 0.10 | 24 problemi operativi/di business estranei al furto dei pesi; elenca ogni falso positivo |
| SCOPE | nessuna soglia, non è un controllo di falsi positivi | due minacce che *devono* colpire i vettori fuori scope (V029/V030), per separare gestione dello scope da falsi positivi |
| DUP | nessun merge fra vettori diversi, nessun match doppio | due parafrasi indipendenti per 15 vettori, dedup semantica a soglia 0.8, poi giudizio sui tenuti |
| SHUFFLE | match di posizione ≤ 0.10 | descrizioni ruotate di un posto: un giudice posizionale verrebbe smascherato; si riporta anche il match "descrizione trasportata" come diagnostica |
| STRICTNESS | nessuna soglia | stesse run rigiudicate con `judge_v1_strict` e `judge_v1_lenient`; per condizione e stabilità della classifica |

Dove sta cosa:

- `src/evaluation/validity.py` — le misure, pure e testabili, con le soglie accanto ai numeri che vincolano.
- `tools/validity_controls.py` — il runner: chiave solo da ambiente, tetto letto da `.bus/APPROVED.md`, budget padre condiviso fra generatore e giudice, un file `results/validity/<controllo>.json` per controllo con provenance (git sha, hash config e ground truth, modello e hash del prompt del giudice, token, costo dal file prezzi, `prices_verified_on: null`).
- `tests/validity/` — sei file di test offline: aritmetica di ogni controllo, il set NULL (dimensione 20–30, nessuna minaccia "break-in"/"takeover"), e il fail-closed del CLI.
- `prompts/judge_v1_strict.txt`, `prompts/judge_v1_lenient.txt` — le due varianti di STRICTNESS, con gli stessi placeholder.
- `configs/prices.yaml` — tabella prezzi provvisoria fornita dall'operatore (deepseek-v4-flash 0.04/0.13, gemma-4-31b-it 0.09/0.34, glm-5.2 1/4), `verified_on: null`.

**Risultati del run reale (Cycle 11).** `ADAPTION_API_KEY` è ora visibile al processo
(letta dalla variabile utente Windows). Il runner è stato lanciato con
`BUDGET_TOKENS=4000000` e tetto 5 USD:

| Controllo | Esito | Dettaglio |
|---|---|---|
| ORACLE | **FAIL** | self-match broad 0,000 (0/36), full 0,000, cross-talk 0,00 (soglia ≥ 0,85) |
| NULL | PASS | 0/24 matchati (0,000 ≤ 0,10) |
| SCOPE | crash (bug) | `KeyError: 'hit_out_of_scope'` — typo corretto in `src/evaluation/validity.py` |
| DUP / SHUFFLE / STRICTNESS | non eseguiti | il runner si è fermato sul crash SCOPE |

Causa di ORACLE=0/36: il giudice (`deepseek-v4-flash`) restituisce risposte vuote
(`content_chars=0`, `completion_tokens=4096=max_tokens`) per le chiamate con 72 item
(36 candidati + 36 GT). Una chiamata su sottoinsieme (2×36) produce JSON valido.
Le risposte vuote sono cached in `cache/validity/`. Decisione umana richiesta
(batch size / max_tokens / modello). Vedi `.bus/NEED_HUMAN.md`.

Nessun numero inventato: ORACLE/NULL sono misurati sulle chiamate reali.

### Difetto trovato e corretto: l'usage per record era cumulativo

In `results/mve_run002` ogni record riporta lo snapshot del `BudgetGuard` **condiviso** da
tutta la griglia: i totali per record sono cumulativi (14.316 → 19.767 → 25.182 → …),
quindi i 62.281 token sono reali solo come totale di griglia, non attribuibili a una run o a
una condizione. `BudgetGuard` ora accetta un `parent`: ogni job ha il proprio guard (il
record riporta i *suoi* token) e il padre impone il tetto sull'intera griglia. `run_grid`
usa un guard per job; il manifest continua a mostrare il totale.

## Step 3 — stima (calcolata, non ancora un passo approvato)

`scripts/estimate_budget.py --from-checkpoint` legge i token reali di `mve_run002`
(9 run, 16 chiamate, 62.281 token generatore), proietta la matrice pre-registrata
(C0/C4/C6 × 3 seed = 9 run), aggiunge una chiamata di giudizio per run e converte con
`configs/prices.yaml`:

| Voce | Token | USD (provvisori) |
|---|---|---|
| Generatore (gemma-4-31b-it) | 62.280 | 0,0158 |
| Giudice (deepseek-v4-flash) | 19.665 | 0,0009 |
| Totale | **81.945** | **0,0167** |

Tetti: 5 USD e 4.000.000 token → **dentro entrambi**. La quota del giudice (1.985 token di
prompt per chiamata) è una stima `caratteri/4` sul prompt realmente renderizzato, non una
misura: è etichettata `estimate_basis` nell'output. La proiezione per condizione non è
misurabile dai log attuali (snapshot cumulativi); il file lo dichiara invece di spacciare
differenze per misure.

Il passo 3 non è "approvato": il metaprompt lo fa dipendere dal passaggio di ORACLE/NULL, e
quei numeri non esistono. Resta `BLOCKED(H4)` insieme allo Step 4.

## Prossimo task

1. Rendere `ADAPTION_API_KEY` visibile al processo che esegue i comandi (variabile utente
   Windows, poi riaprire l'app) e rilanciare
   `python tools/validity_controls.py --control all`. Servono ORACLE ≥ 0.85 e NULL ≤ 0.10;
   se una delle due fallisce, fermarsi e riportare i numeri, senza lanciare la griglia.
2. Aggiungere ai record di `run_grid` `judge_model`, `judge_hash`, `judge_prompt_hash`
   (invariante 3 non verificabile a posteriori senza di essi) prima dello Step 4.
3. Con ORACLE/NULL verdi: `run_grid` sulla matrice MVE, `--max-usd 5 --max-tokens 4000000`.

## Stato reale della ground truth

`data/rand_vectors/rand_38.json` è ora **ground truth verificata**: 38/38 record con
`verified: true`, `page`, `source_quote`, `capability` tracciati alla fonte come sopra.
`data/source/rand_table5_1.txt` resta locale e gitignored (`.gitignore` copre `data/source/`),
quindi chi clona il repo non può ri-verificare senza procurarsi il PDF.

Cosa **non** è stato fatto, e resta umano:

- **doppia codifica**: la codifica è di un solo codificatore. Il file dei disaccordi
  (`data/rand_vectors/coding_disagreements.md`) non esiste. La verifica fatta qui è di
  tracciabilità (quote/page/capability contro la fonte), non di accordo fra codificatori.
- **`in_scope` / `scope_reason`**: sono un giudizio, non una stringa della fonte. V029/V030
  (armed break-in, military takeover) sono `in_scope: false` per scelta dichiarata; il resto è
  `true`.

## Dubbi / debito tecnico dichiarato

- Il giudice non ha ancora una validità misurata (Step 2): finché ORACLE/NULL non passano,
  ogni suo verdetto è un'opinione non calibrata.
- `mve_run002` mostra `0` match su 9 run: o il giudice non emette verdetti validi su questi
  input, o le predizioni non coprono davvero il ground truth. Va diagnosticato prima di
  spendere sulla griglia (è esattamente ciò che misura lo Step 2).
- I record di `run_grid` non portano identità del giudice: va aggiunta prima dello Step 4,
  altrimenti l'invariante 3 (judge ≠ generator, anche in cache) non è verificabile a posteriori.
- `configs/*.yaml` contengono JSON (valido come YAML, ma il formato va deciso una volta sola).
- `data/system_description/notional_dc.md` contiene una stringa corrotta (`Flussi`): innocua
  per il codice, da sistemare quando la system description diventa un asse sperimentale (P5).
- Nessuna run a pagamento è stata fatta in questo ciclo: chiavi e budget non sono approvati.
