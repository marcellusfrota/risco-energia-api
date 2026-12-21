"""Medição de tempo e memória (D-054 §5.8)."""

from types import SimpleNamespace
from typing import Any

import pytest

from risco_energia_ce.product_cli import measure
from risco_energia_ce.product_cli.commands import measurement_step
from risco_energia_ce.product_cli.measure import measured


def _process_with(monkeypatch: pytest.MonkeyPatch, info: SimpleNamespace) -> None:
    monkeypatch.setattr(
        measure.psutil, "Process", lambda: SimpleNamespace(memory_info=lambda: info)
    )


def test_measured_records_seconds_and_peak_memory() -> None:
    record: dict[str, Any] = {}
    with measured(record, "passo"):
        sum(range(1000))
    assert record["passo"]["segundos"] >= 0
    assert record["passo"]["pico_memoria_bytes"] > 0


def test_peak_commit_is_the_pagefile_peak_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    _process_with(monkeypatch, SimpleNamespace(peak_wset=10, peak_pagefile=30, rss=5))
    assert measure.peak_commit_bytes() == 30


def test_peak_commit_is_none_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    _process_with(monkeypatch, SimpleNamespace(rss=5))
    assert measure.peak_commit_bytes() is None


def test_measured_records_reserved_memory() -> None:
    record: dict[str, Any] = {}
    with measured(record, "passo"):
        sum(range(1000))
    assert "pico_memoria_reservada_bytes" in record["passo"]


def test_measurement_step_takes_the_label() -> None:
    assert measurement_step("sp", None) == "publish_sp"
    assert measurement_step("ce", "sem_treino") == "publish_ce_sem_treino"
