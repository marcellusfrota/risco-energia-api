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
from risco_energia_ce.regions import SP
from risco_energia_ce.sources.manifest import write_manifest
from risco_energia_ce.sources.models import (
    Evidence,
    ManifestResource,
    Role,
    Selection,
    SourceEntry,
    SourcesManifest,
)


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


def test_sp_not_ready_without_distributor_files(tmp_path: Path) -> None:
    paths = RegionProductPaths(tmp_path)
    current = paths.current
    current.mkdir(parents=True)
    today = [paths.panel(current, d.slug) for d in SP.distributors]
    today += [paths.sheet_trechos(current), paths.sheet_circuits(current), paths.info(current)]
    for f in today:
        f.write_bytes(b"")
    assert state_build.sp_product_ready(paths) is False
    for d in SP.distributors:
        paths.distributor_hours(current, d.slug).write_bytes(b"")
        paths.distributor_durations(current, d.slug).write_bytes(b"")
    assert state_build.sp_product_ready(paths) is False
    for d in SP.distributors:
        paths.distributor_quality(current, d.slug).write_text("{}", encoding="utf-8")
    assert state_build.sp_product_ready(paths) is True


def _raw_state(tmp_path: Path) -> dict[int, YearState]:
    raw = tmp_path / "data" / "produto" / "raw" / "a.parquet"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"12345")
    return _state()  # size_bytes 1: o estado ficou para trás do arquivo em disco


@pytest.mark.parametrize(
    ("manifest", "expected"),
    [
        ([(4, "2026-11-12T17:36:38"), (5, "2026-12-14T12:50:41")], date(2026, 12, 14)),
        ([(4, "2026-11-12T17:36:38")], None),
    ],
)
def test_rebuild_sp_takes_the_snapshot_that_matches_the_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    manifest: list[tuple[int, str]],
    expected: date | None,
) -> None:
    got: dict[str, Any] = {}

    def fake_rebuild(*_: Any, snapshot: date | None = None, **__: Any) -> None:
        got["snapshot"] = snapshot

    state = _raw_state(tmp_path)
    monkeypatch.setattr(state_build, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(state_build, "manifest_snapshots", lambda year: manifest)
    monkeypatch.setattr(state_build, "rebuild_region_product", fake_rebuild)
    state_build.rebuild_sp(duckdb.connect(), state, date(2026, 12, 16))
    assert got == {"snapshot": expected}


def test_manifest_snapshots_reads_the_interruption_resources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def resource(name: str, size: int | None, lm: str | None) -> ManifestResource:
        return ManifestResource(
            resource_id=f"id-{name}",
            name=name,
            format="PARQUET",
            role=Role.DATA,
            year=2026,
            reference_date=None,
            url=f"https://exemplo.invalid/{name}",
            size_bytes_catalog=size,
            last_modified=lm,
            selection=Selection.SELECTED,
            http=None,
        )

    def source(source_id: str, resources: list[ManifestResource]) -> SourceEntry:
        return SourceEntry(
            source_id=source_id,
            title="t",
            catalog="ckan",
            catalog_url="https://exemplo.invalid",
            license="ODbL",
            discovery_method="teste",
            evidence=Evidence.CONFIRMED_IN_DATA,
            resources=resources,
        )

    manifest = SourcesManifest(
        "2026-12-04T00:00:00Z",
        "teste",
        5,
        [
            source(
                "aneel_interrupcoes",
                [
                    resource("interrupcoes-2025.parquet", 10, "2026-11-12T17:36:38"),
                    resource("interrupcoes-2026.parquet", 20, "2026-12-14T12:50:41"),
                    resource("dicionario-2026.pdf", 30, None),
                ],
            ),
            source("outra", [resource("outra-2026.parquet", 40, "2026-01-01T00:00:00")]),
        ],
    )
    path = tmp_path / "sources.yaml"
    write_manifest(manifest, path)
    monkeypatch.setattr(state_build, "SOURCES_MANIFEST", path)
    assert state_build.manifest_snapshots(2026) == [(20, "2026-12-14T12:50:41")]
