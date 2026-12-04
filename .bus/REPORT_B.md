# REPORT_B — Ciclo 7 (C1 Ground truth RAND-38)

## Stato
Task C1 completato: `data/rand_vectors/rand_38.json` aggiornato allo schema pulito
(description, page, capability OC1-OC5, provenance obbligatorio). Codici `SL5-` rimossi
da `sl5_controls` (lista vuota); mapping control preserved in `src/models/control_mapper.py`.
Creato `data/rand_vectors/uncertain_vectors.md` (38 vettori, provenance non verificata).
Aggiornato `tests/test_rand_vectors_schema.py`.

## Verifica
- `pytest -q`: 126 passed, 4 skipped, exit 0.
- Nessuna chiamata di rete nei test.

## Vincoli rispettati
- Solo commit locali (no push, vincolo infohazard).
