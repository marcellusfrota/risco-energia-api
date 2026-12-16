"""SP na rotina: falha de SP vira status, sem derrubar o CE (D-054 §5.7)."""

from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pytest

from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.product import state_build
from risco_energia_ce.product.region_product import RegionProductPaths
from risco_energia_ce.product.update import YearState


def _state() -> dict[int, YearState]:
    return {
        2026: YearState(
            2026,
            "u",
            1,
            None,
            "s",
            "data/produto/raw/a.parquet",
            "data/produto/extratos/a.parquet",
        )
    }


def test_raw_by_year_points_to_the_product_raw_files() -> None:
    out = state_build.raw_by_year(_state())
    assert out[2026].name == "a.parquet" and out[2026].is_absolute()


def test_sp_failure_becomes_a_status(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def boom(*_: Any, **__: Any) -> Any:
        raise MissingInputError("painel ausente")

    monkeypatch.setattr(state_build, "sp_paths", lambda: RegionProductPaths(tmp_path))
    monkeypatch.setattr(state_build, "rebuild_sp", boom)
    out = state_build.update_sp(duckdb.connect(), _state(), date(2026, 12, 16), changed=True)
    assert out == {"status": "erro: painel ausente"}


def test_sp_not_ready_forces_a_rebuild(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []

    def publish(*_: Any, **__: Any) -> Path:
        calls.append("publish")
        return tmp_path / "sp.json"

    monkeypatch.setattr(state_build, "sp_paths", lambda: RegionProductPaths(tmp_path))
    monkeypatch.setattr(state_build, "rebuild_sp", lambda *a, **k: calls.append("rebuild"))
    monkeypatch.setattr(state_build, "publish_sp", publish)
    out = state_build.update_sp(duckdb.connect(), _state(), date(2026, 12, 16), changed=False)
    assert calls == ["rebuild", "publish"] and out == {"status": "ok", "arquivo": "sp.json"}
