"""Price-table loading: no prices means no cost, never a guessed one."""

from __future__ import annotations

import json

import pytest

from src.models.prices import PriceTableError, estimate_usd, load_price_table, price_for, require_price


def test_repository_price_file_is_provisional_and_complete():
    table = load_price_table()
    assert table["schema"] == "price-table-v1"
    assert table["verified_on"] is None
    for model in ("deepseek-v4-flash", "gemma-4-31b-it", "glm-5.2"):
        assert price_for(table, model) is not None


def test_missing_model_has_no_price(tmp_path):
    path = tmp_path / "prices.yaml"
    path.write_text(json.dumps({"models": {"a": {"input_per_million": 1, "output_per_million": 2}}}), encoding="utf-8")
    table = load_price_table(path)
    assert price_for(table, "b") is None
    with pytest.raises(PriceTableError):
        require_price(table, "b")


def test_malformed_price_file_is_refused(tmp_path):
    path = tmp_path / "prices.yaml"
    path.write_text(json.dumps({"schema": "price-table-v1"}), encoding="utf-8")
    with pytest.raises(PriceTableError):
        load_price_table(path)


def test_estimate_usd_returns_none_without_prices():
    assert estimate_usd(None, 100, 100) is None
    assert estimate_usd({"input_per_million": 1.0, "output_per_million": 2.0}, 1_000_000, 1_000_000) == 3.0
