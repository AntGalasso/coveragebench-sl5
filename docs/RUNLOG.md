# RUNLOG — CoverageBench-SL5

Registro cronologico di ogni chiamata a pagamento e di ogni decisione sperimentale. Si aggiunge in coda, non si riscrive. Chi lancia una run compila la voce PRIMA (sezione "Prima") e DOPO (sezione "Dopo").

## Regole
1. Nessuna run non-smoke prima di: `python tools/audit.py` exit 0, task T0-M (judge) concluso e AUDITOR PASS, `docs/PREREG.md` committato (annota l'hash qui sotto).
2. Ogni run ha un `run_id`, un manifest in `results/` e una voce qui. Run senza voce = non citabili nel paper.
3. Le run falliti, interrotti o scartati restano nel registro, con il motivo.
4. Qualsiasi deviazione da PREREG va scritta in "Deviazioni" con data e motivazione, prima di vedere i risultati.
5. Chiavi API solo in variabili d'ambiente. Mai in questo file, nei log o nei messaggi.

## Stato pre-registrazione
- PREREG commit: `<hash>` — data: `<YYYY-MM-DD hh:mm>`
- Ultimo aggiornamento: Cycle 9 (2026-12-06). Nessuna run eseguita: chiavi non disponibili (H3) e
  ground truth non verificata (H1). Le voci sotto restano quindi vuote per scelta, non per dimenticanza.
- Ground truth: verified `<n>/38`, fonte `data/source/*.txt` (sha256 `<hash>`)
- Judge: prompt `prompts/judge_v1.txt` (sha256 `<hash>`), modello `<id>`, kappa vs umano `<valore>` su 40 match

## Modelli e prezzi (compilati dall'umano da docs.adaptionlabs.ai, con data di verifica)
| Ruolo | Provider/modello | $/M in | $/M out | Verificato il |
|---|---|---|---|---|
| Generator A | adaption/`<id>` | | | |
| Generator B | adaption/`<id>` (famiglia diversa) | | | |
| Judge | adaption/`<id>` (≠ generator) | | | |

## Voci

### RUN-000 — Smoke test (esempio di voce)
**Prima**
- Data/ora: · Operatore: · Git hash: · Audit: exit `<0/1>` (incolla l'ultima riga)
- Scopo: verificare connettività, JSON parsabile, usage reale, costo per chiamata. Nessun risultato scientifico.
- Comando: `python tools/smoke_adaption.py --trials 3`
- Budget massimo autorizzato: `<token / USD>` — approvato da: `<nome>`

**Dopo**
- File: `results/smoke_adaption_<stamp>.jsonl`
- Per modello: successi `<n/N>`, JSON valido `<n/N>`, latenza media, token out medi, $/chiamata
- Anomalie (429, usage mancante, risposte in prosa, troncamenti `finish_reason=length`):
- Decisione: modelli scelti per generator/judge e perché:

### RUN-001 — `<pilot P0 / MVE P1 / ...>`
**Prima**
- Tier: · Condizioni: · Seed: · Modello generator: · Modello judge: · Profilo: · System description (sha256):
- Stima token/costo da `scripts/estimate_budget.py`: · Tetto `BUDGET_TOKENS`: · Approvato da:
- Git hash · Audit exit · Versioni prompt (sha256 per condizione):

**Dopo**
- Manifest: `results/<run_id>/manifest.json` · Cache: `cache/` (n risposte) · Token reali: · Costo reale:
- Parse failure per condizione: · Run interrotte/riprese: · Chiamate rifiutate (429/5xx):
- Controlli di validità eseguiti con questo judge (ORACLE/NULL/DUP): esito
- Risultati primari (rimando al file, non copiare numeri a mano):
- Deviazioni da PREREG: nessuna / `<descrizione>`
- AUDITOR: PASS/FAIL, voce in `docs/AUDIT_LOG.md`

## Deviazioni dalla pre-registrazione
(data — cosa — perché — decisa prima di vedere i risultati? sì/no)

## Incidenti
(es. dati fabbricati intercettati dall'audit, bug nel matcher, risultati scartati: data, descrizione, correzione, commit)
- 2026-12-05: l'agente builder aveva scritto in `rand_38.json` pagine, provenance e capability costanti (`page: 42`, `[OC1,OC2]`) e descrizioni a template, passando i test. Intercettato da `tools/audit.py`; dati azzerati a `null` con `verified: false` (commit `d9876e6`).
- 2026-12-06: `tools/smoke_adaption.py` conteneva una tabella di prezzi non verificata; sostituita da `--prices` opzionale, con costo `null` quando i prezzi non sono forniti.
- 2026-12-06: `exact_match` confrontava ancora gli id: 38 minacce spazzatura con id V001–V038 davano recall 1.0. Risolto nel commit `d1a20ce`: matching solo tramite giudice, check HARD `id-leak` nell'audit, test negativo in `tests/test_matching.py`. Rimosso anche il campo residuo `capability_level` da `rand_38.json` (nessuna fonte, non nello schema v5).