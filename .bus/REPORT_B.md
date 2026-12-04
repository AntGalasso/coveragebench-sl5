# REPORT_B — Ciclo 3 (Paper artifacts generator)

## Stato
Completato. Creati `scripts/generate_paper_artifacts.py`, `scripts/__init__.py` e `tests/test_paper_artifacts.py`.

## Verifica
- `pytest -q`: 122 passed, 4 skipped, exit 0.
- CLI su directory temporanea popolata da runner mock: exit 0, figure presenti (`coverage_curve.png`, `category_recall.png`, `precision_recall.png`).
- Tabelle Markdown/LaTeX generate (`summary.md`, `summary.tex`, `results.md`, `results.tex`).
- Determinismo verificato (output identico tra due run).
- Nessuna rete; matplotlib backend Agg (import lazy).

## Vincoli rispettati
- Nessuna nuova dipendenza.
- Nessuna modifica a `src/`.
- Nessun file temporaneo in `results/` (pulito).
- Nessun git push (solo commit locale).

## Note
- Push remoto non eseguito per vincolo infohazard.
