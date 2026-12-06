"""Operator-supplied price table (USD per million tokens).

There is no built-in price list in this repository: every price comes from a
file the operator supplies. ``verified_on`` records whether those numbers were
checked against a provider invoice or price list; while it is ``null`` every
cost derived from the table is provisional and must be labelled so.

A model missing from the table has *no* price. Callers that need a cost must
then report ``cost_known: false`` instead of guessing (PREREG §5).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PRICE_FILE = ROOT / "configs" / "prices.yaml"
SCHEMA = "price-table-v1"


class PriceTableError(ValueError):
    """The price file is missing, malformed or lacks a model the caller needs."""


def load_price_table(path: Any = None) -> Dict[str, Any]:
    p = Path(path) if path is not None else DEFAULT_PRICE_FILE
    if not p.is_absolute() and not p.exists():
        cand = ROOT / p
        if cand.exists():
            p = cand
    if not p.is_file():
        raise PriceTableError(f"price file not found: {p}")
    text = p.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover - PyYAML optional
            raise PriceTableError(f"price file is not JSON and PyYAML is unavailable: {p}") from exc
        data = yaml.safe_load(text)
    if not isinstance(data, dict) or not isinstance(data.get("models"), dict):
        raise PriceTableError(f"price file must be an object with a 'models' mapping: {p}")
    return data


def price_for(table: Dict[str, Any], model: Optional[str]) -> Optional[Dict[str, float]]:
    """``{"input_per_million", "output_per_million"}`` or ``None`` when absent."""
    if not model:
        return None
    entry = (table or {}).get("models", {}).get(str(model))
    if not isinstance(entry, dict):
        return None
    try:
        return {
            "input_per_million": float(entry["input_per_million"]),
            "output_per_million": float(entry["output_per_million"]),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise PriceTableError(f"model {model!r} has an incomplete price entry: {exc}") from exc


def require_price(table: Dict[str, Any], model: Optional[str]) -> Dict[str, float]:
    prices = price_for(table, model)
    if prices is None:
        raise PriceTableError(
            f"no price for model {model!r} in the price table; add it or run with cost_known=false"
        )
    return prices


def estimate_usd(
    prices: Optional[Dict[str, float]],
    prompt_tokens: Optional[int],
    completion_tokens: Optional[int],
) -> Optional[float]:
    if not prices or prompt_tokens is None or completion_tokens is None:
        return None
    return (
        float(prompt_tokens) * float(prices["input_per_million"]) / 1_000_000.0
        + float(completion_tokens) * float(prices["output_per_million"]) / 1_000_000.0
    )
