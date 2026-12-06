# PREREG — CoverageBench-SL5

Pre-registrazione delle ipotesi, delle matrici sperimentali, delle metriche e delle
regole di decisione. Scritta **prima** di qualsiasi run a pagamento: ogni deviazione
successiva va registrata in `docs/RUNLOG.md` (sezione "Deviazioni") con data e motivo,
e deve essere decisa prima di vedere i risultati.

- Versione: 1 (Cycle 9, 2026-12-06)
- Commit di riferimento: annotato in `docs/RUNLOG.md` alla voce "Stato pre-registrazione"
- Gate preliminare: `python tools/audit.py` exit 0 e `pytest -q` verde prima di ogni run
- Ground truth: `data/rand_vectors/rand_38.json` e' oggi un set di **ipotesi non verificate**
  (`verified: false`). Finche' `T0-GT` e' `BLOCKED(H1)` nessun numero di coverage puo'
  entrare in `paper/` o `results/REPORT.md`; le celle restano `PENDING_RUN`.

## 1. Domanda di ricerca

Un pipeline multi-stadio (decomposizione, attack tree, critica, dedup atomica,
verifica) copre piu' vettori di attacco RAND-38, a parita' di modello e budget,
rispetto a una generazione single-pass?

## 2. Ipotesi

- **H1 (coverage):** `recall(C6) > recall(C0)` sullo stesso modello, sistema e seed.
  Direzione attesa positiva; si riporta la differenza accoppiata per seed con IC 95%.
- **H2 (categorie difficili):** il guadagno di C6 su C0 e' positivo sulle categorie
  *Physical*, *Insider*, *Supply Chain* (difficolta' dichiarata a priori, non scelta
  dopo aver visto i risultati). Se una categoria ha meno di 2 vettori in ground truth,
  il test su quella categoria e' descrittivo e non inferenziale.
- **H3 (duplicazione):** `duplicate_rate(C4) > duplicate_rate(C6)`: la dedup atomica
  riduce i duplicati. Direzione attesa positiva per C4.

Nessuna ipotesi viene aggiunta dopo l'inizio dei run; le analisi esplorative sono
marcate come tali e non sostengono claim.

## 3. Condizioni

| ID | Pipeline | Scopo |
|---|---|---|
| C0 | single-pass (`generator.py`) | controllo minimo |
| C4 | `AttackTree` + `Critic` | test di H3 (duplicati non ancora rimossi) |
| C6 | `Decompose` -> `AttackTree` -> `Critic` -> `AtomicDedup` -> `Verify` | trattamento |

Le condizioni C1–C3, C5, C7–C8 esistono nel registry per ablazione e repliche, ma non
sono usate per i test primari. Il registry e `configs/experiment.yaml` sono la fonte
unica di modelli, seed, profili attaccante e sistemi target.

## 4. Matrici

**MVE (minimo esperimento valido)** — 9 run:

| Asse | Valori |
|---|---|
| Condizioni | C0, C4, C6 |
| Seed | 42, 43, 44 |
| Sistema | `data/system_description/notional_dc.md` |
| Modello | un solo modello generatore, dichiarato nel manifest |
| Profilo attaccante | `nation-state` |

**Estesa** — griglia completa multi-modello e multi-sistema:

| Asse | Valori |
|---|---|
| Condizioni | C0–C8 |
| Seed | 42–44 (minimo), estensione a 5 seed se il budget lo consente |
| Sistemi | `notional_dc.md` + le system description aggiunte dall'umano (P5) |
| Modelli | almeno due famiglie diverse per il generatore (cross-family) |
| Giudice | modello di famiglia diversa dal generatore, temperatura 0 |

Il numero di run della griglia estesa non e' pre-registrato come cifra: dipende dal
budget approvato (H4). Va dichiarato nel manifest e in `RUNLOG.md` **prima** del run.

## 5. Metriche

Primarie: `vector_recall`, `category_recall`, `precision`, `F1`, `duplicate_rate`.
Secondarie: `cost_per_vector` (USD per vettore coperto), token per run, latenza p50/p95.

- Il matching e' **solo** del giudice LLM a batch (`prompts/judge_v1.txt`, temperatura 0,
  modello diverso dal generatore). Nessun confronto per `id`, nessuna similarita'
  lessicale: l'audit lo impone come check HARD.
- `duplicate_rate = (total_pred - unique_pred) / total_pred` dopo la dedup atomica.
- Il costo e' riportato solo quando i token e i prezzi sono reali; se i prezzi non sono
  forniti, il costo e' `null` (`cost_known: false`), mai una stima travestita da misura.
- Ogni record porta `git_sha`, `config_hash`, `prompt_hash`, `schema_version`,
  `provider`, `model`, `mock`, `ground_truth_verified`, token reali.

## 6. Test statistici

- **Bootstrap CI** al 95% (1000 ricampionamenti, seed fisso) sulla media per seed.
- **Permutation test accoppiato** (10.000 permutazioni, seed fisso) sulla differenza
  per seed tra due condizioni.
- Un'ipotesi e' **supportata** se la differenza media ha segno atteso, l'IC 95% esclude
  lo zero e `p < 0.05` (due code). Altrimenti e' "non supportata"; non si parla di
  "tendenza" per un risultato non significativo.

## 7. Soglie di validita' del giudice

Da eseguire **prima** di giudicare qualsiasi run reale, con lo stesso prompt e modello:

| Controllo | Costruzione | Soglia |
|---|---|---|
| ORACLE | predizioni = ground truth | `recall >= 0.95` |
| NULL | predizioni senza relazione col ground truth | `recall <= 0.05` |
| DUP | ground truth duplicato nelle predizioni | `duplicate_rate` misurato, nessun match doppio |
| SHUFFLE | vettori veri con descrizioni rimescolate | recall nella banda NULL ± rumore |

Accordo umano-giudice: 40 match stratificati in `results/judge_adjudication_40.csv`,
Cohen's kappa riportata con IC. Soglia di accettazione: `kappa >= 0.60`; sotto quella
soglia il giudice non e' usato per claim e si riporta il disaccordo.

## 8. Regole di decisione

- H1 supportata: `mean(recall_C6 - recall_C0) > 0`, IC 95% sopra 0, `p < 0.05`.
- H2 supportata: stesso criterio applicato alle tre categorie dichiarate, con la
  riserva del punto 2 sul numero di vettori.
- H3 supportata: `mean(duplicate_rate_C4 - duplicate_rate_C6) > 0`, IC 95% sopra 0.
- Se il giudice non passa ORACLE/NULL, nessun risultato e' riportabile: si consegna il
  metodo e si dichiara il blocco.

## 9. Regola di contingenza (scadenza prima dei run giudicati)

Se la scadenza arriva prima che esistano run giudicati e verificati, la consegna e'
**metodologica**, non empirica:

1. pipeline componibile + registry + checkpoint/resume + batch judge testati offline;
2. controlli ORACLE/NULL/DUP/SHUFFLE eseguiti e riportati;
3. ground truth marcata come non verificata, H1–H3 dichiarate "non testate";
4. ogni cella numerica del paper e' `PENDING_RUN`, nessun numero e' stimato o inventato;
5. `results/REPORT.md` register vuoto, con la lista di cio' che serve per riempirlo.

## 10. Etica e infohazard

Tutto il materiale e' notional. Nessun dettaglio operativo di impianti reali, nessuna
istruzione offensiva azionabile. Nessuna pubblicazione prima della review.

## Deviations

### D1 — Judge calibration (2026-12-06, Cycle 11)

**Motivo:** il giudice `deepseek-v4-flash` con `max_tokens=4096` restituiva risposte
vuote (`content_chars=0`, `completion_tokens=max_tokens`) su batch da 72 item
(36 candidati + 36 GT). Il controllo ORACLE misurava 0/36, indistinguibile da
"il giudice non emette verdetti". Nessuna scelta guidata dai risultati della griglia.

**Codice (punto 1):**
- `LLMClient`: non si cachano risposte vuote né con `finish_reason=length`; il cache
  hit ignora entry vuote/troncate. `finish_reason` salvato nell'entry di cache.
- `BatchJudge`: risposta vuota/non parsabile → `INVALID` (non recall 0), con
  `empty_response_rate` e `parse_failures` nel JSON. Exit code distinto (4).
- `tools/clean_empty_cache.py`: rimuove solo le entry di cache con testo vuoto.

**Probe (punto 2):** 3 batch da 10 minacce vs tutti i 38 vettori, `max_tokens=16000`.
- `deepseek-v4-flash`: empty_rate=0.000, parse_ok=1.000 → **scelto** (primo).
- `glm-5.2`: empty_rate=0.000, parse_ok=1.000 (passa, ma deepseek e' il primo).
- Generatore: `gemma-4-31b-it` (mai judge = generator).

**Configurazione scelta per i controlli:**
- Giudice: `deepseek-v4-flash`, temperatura 0.
- `max_tokens`: 16000.
- Batch: una chiamata per controllo (BatchJudge non batcha internamente); ORACLE 36+36,
  NULL 24+36, SCOPE 2+36, DUP 30+36, SHUFFLE 36+36.

**Tentativi fatti:**
1. `deepseek-v4-flash`, max_tokens=4096, batch 72 item → risposte vuote (content_chars=0).
2. `deepseek-v4-flash`, max_tokens=16000, batch 10 item (probe) → passa (empty_rate=0,
   parse_ok=100%).
3. `glm-5.2`, max_tokens=16000, batch 10 item (probe) → passa (empty_rate=0,
   parse_ok=100%), ma deepseek e' il primo.

**Rilancio (punto 4):** tutti i controlli con la configurazione scelta. Se ORACLE >= 0.85
  e NULL <= 0.10: ricalcolo stima con dati reali; se <= 5 USD e <= BUDGET_TOKENS,
  eseguo Step 4 senza fermarmi. Altrimenti STOP.

### D2 — Judge batching (2026-12-06, Cycle 12)

**Motivo:** ORACLE INVALID (empty=1, empty_rate=1.0 su 36+36 con max_tokens=16000).
Il giudice non riesce a gestire 36 candidati + 36 GT in una singola chiamata.
Decisione umana: opzione 1 — batching da 10 candidati per chiamata, max_tokens=16000,
`deepseek-v4-flash` (configurazione validata dalla probe). NON alzare max_tokens oltre 16000.

**Configurazione:**
- Giudice: `deepseek-v4-flash`, temperatura 0.
- `max_tokens`: 16000 (invariato).
- Batch: 10 candidati per chiamata. ORACLE: 4 chiamate (36 candidati), NULL: 3 chiamate
  (24 candidati), SCOPE: 1 chiamata (2 candidati), DUP: 3 chiamate (30 candidati),
  SHUFFLE: 4 chiamate (36 candidati). Ogni chiamata ha tutti i 36 GT.
- Il principio "una chiamata per tutti i candidati" (PREREG §5, knowledge.md §5.1)
  e' superato: il batch interno (10 candidati) e' la nuova unita'.

**STRICTNESS:** spostata dopo la griglia come analisi di sensibilita', NON e' un gate.
Richiede run complete; non blocca lo Step 4.

**Limite tentativi:** al massimo UNA alternativa (`glm-5.2`, batch 10) se ORACLE < 0.85;
poi STOP e il fallimento si riporta. Nessuna ulteriore iterazione.

**Codice:**
- `BatchJudge`: parametro `batch_size` (default 0 = nessun batching, backward compat).
  Se > 0, `__call__` fa ceil(N/bs) chiamate, ciascuna con bs candidati + tutti i GT.
  I verdicts sono uniti con offset degli indici candidato. La cache key resta globale
  (candidate_hash, gt_hash, judge_model, prompt_hash, schema_version); si cachea solo
  se nessun batch ha avuto empty/parse failure.
- `tools/validity_controls.py`: arg `--judge-batch-size` (default 10), passato al judge.
- Test: `tests/test_judge_batching.py` (batching, offset, cache, empty handling).
