"""Medição de tempo e memória (D-054 §5.8)."""

from typing import Any

from risco_energia_ce.product_cli.measure import measured


def test_measured_records_seconds_and_peak_memory() -> None:
    record: dict[str, Any] = {}
    with measured(record, "passo"):
        sum(range(1000))
    assert record["passo"]["segundos"] >= 0
    assert record["passo"]["pico_memoria_bytes"] > 0
