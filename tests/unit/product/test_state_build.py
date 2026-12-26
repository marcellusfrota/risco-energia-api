"""SP na rotina: falha de SP vira status, sem derrubar o CE (D-054 §5.7). E as entradas da
página da distribuidora: retrato, agregados e qualidade (esquema 3)."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import pytest

from risco_energia_ce.config import PRODUCT_FITS_DIR
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.product import state_build
from risco_energia_ce.product.region_product import RegionProductPaths
from risco_energia_ce.product.site_build import SiteContent, SiteInputs
from risco_energia_ce.product.update import YearState, save_state
from risco_energia_ce.product.vitrine import EMPTY_VITRINE
from risco_energia_ce.profiling.columns import quote_literal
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
from tests.unit.product.trechos_fixture import write_trechos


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


def _cloud_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[int, YearState]:
    """Dois anos no estado e nenhum arquivo nacional em disco, como na rotina na nuvem."""
    monkeypatch.setattr(state_build, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(state_build, "PRODUCT_SP_DIR", tmp_path / "sp")
    monkeypatch.setattr(state_build, "manifest_snapshots", lambda year: [])
    return {
        year: YearState(year, "u", 5, modified, "s", f"raw/{year}.parquet", f"ext/{year}.parquet")
        for year, modified in ((2025, "2026-11-12T17:34:39"), (2026, "2026-12-14T12:50:41"))
    }


def _sp_extracts(tmp_path: Path, year: int) -> list[Path]:
    """Os extratos de SP que a remontagem anterior deixou para o arquivo nacional de `year`."""
    paths = RegionProductPaths(tmp_path / "sp")
    files = [paths.extract(d.slug, Path(f"{year}.parquet")) for d in SP.distributors]
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"extrato")
    return files


def test_rebuild_sp_accepts_missing_raw_when_every_extract_exists(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    got: dict[str, Any] = {}

    def fake_rebuild(*args: Any, snapshot: date | None = None) -> None:
        got.update(raw=args[3], snapshot=snapshot)

    state = _cloud_state(monkeypatch, tmp_path)
    _sp_extracts(tmp_path, 2025)
    _sp_extracts(tmp_path, 2026)
    monkeypatch.setattr(state_build, "rebuild_region_product", fake_rebuild)
    state_build.rebuild_sp(duckdb.connect(), state, date(2026, 12, 16))
    assert got == {
        "raw": {y: tmp_path / "raw" / f"{y}.parquet" for y in (2025, 2026)},
        "snapshot": date(2026, 12, 14),  # sem o arquivo em disco, a data é a do estado
    }


def test_rebuild_sp_requires_raw_when_one_extract_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state = _cloud_state(monkeypatch, tmp_path)
    _sp_extracts(tmp_path, 2025)[-1].unlink()
    _sp_extracts(tmp_path, 2026)
    with pytest.raises(MissingInputError, match=r"2025\.parquet") as error:
        state_build.rebuild_sp(duckdb.connect(), state, date(2026, 12, 16))
    assert "2026.parquet" not in str(error.value)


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


def _year_state(year: int, last_modified: str | None) -> YearState:
    return YearState(year, "u", 1, last_modified, "s", f"r{year}.parquet", f"e{year}.parquet")


def test_ce_snapshot_reads_the_routine_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "estado.json"
    monkeypatch.setattr(state_build, "PRODUCT_STATE", path)
    assert state_build.ce_snapshot(product=True) is None
    save_state(
        {
            2025: _year_state(2025, "2026-01-10T08:00:00"),
            2026: _year_state(2026, "2026-11-12T17:36:38"),
        },
        path,
    )
    assert state_build.ce_snapshot(product=True) == date(2026, 11, 12)
    save_state({2026: _year_state(2026, None)}, path)
    assert state_build.ce_snapshot(product=True) is None


def test_ce_snapshot_in_the_research_reads_the_manifest(monkeypatch: pytest.MonkeyPatch) -> None:
    years: list[int] = []

    def snapshots(year: int) -> list[tuple[int | None, str | None]]:
        years.append(year)
        return [(1, None), (2, "2026-12-14T12:50:41")]

    monkeypatch.setattr(state_build, "manifest_snapshots", snapshots)
    assert state_build.ce_snapshot(product=False) == date(2026, 12, 14) and years == [2026]
    monkeypatch.setattr(state_build, "manifest_snapshots", lambda year: [])
    assert state_build.ce_snapshot(product=False) is None


CE_GOOD = {
    "brier_skill_vs_B0": 0.2,
    "brier_dif_vs_B0_ic95": [-0.05, -0.04],
    "ece": 0.016,
    "roc_auc": 0.77,
}


def _ce_inputs(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> SiteInputs:
    history = write_trechos(
        con, tmp_path / "historico.parquet", [{"inicio": f"2024-{m:02d}-03 08:00"} for m in (1, 2)]
    )
    recent = write_trechos(
        con,
        tmp_path / "recentes.parquet",
        [
            {"inicio": "2026-01-03 08:00", "municipio_ibge": "2304400", "afetados": 20},
            {"inicio": "2026-02-03 08:00", "municipio_ibge": "2304400", "alimentador": "Z"},
        ],
    )
    geo = tmp_path / "circuitos_geo.parquet"
    con.execute(
        "COPY (SELECT 'A' AS CTMT, 3 AS n_segmentos, 100 AS uc_total) "
        f"TO {quote_literal(geo.as_posix())} (FORMAT parquet)"
    )
    holdout = {
        "configuracao": {"modelos_produto": {"semana": "J1", "mes": "J1"}},
        "gate": {
            "criterios": {
                "ece_max": {"semana": 0.03, "mes": 0.05},
                "roc_auc_min": 0.7,
                "ic_do_ganho_exigido_em": ["semana"],
            }
        },
        "horizontes": {
            "resultados": {
                f"{h}/operacional/y_k100": {"validacao": {"J1": CE_GOOD}} for h in ("semana", "mes")
            }
        },
    }
    (tmp_path / "holdout.json").write_text(json.dumps(holdout), encoding="utf-8")
    missing = tmp_path / "ausente.parquet"
    return SiteInputs(
        missing, recent, history, geo, missing, tmp_path / "holdout.json", missing, None
    )


def test_ce_pages_use_the_history_and_the_recent_trechos(tmp_path: Path) -> None:
    con = duckdb.connect()
    inputs = _ce_inputs(con, tmp_path)
    circuits = pd.DataFrame(
        {"alimentador": ["A"], "municipio_ibge": ["2304400"], "uc_total": [100], "uc_horas": [40.0]}
    )
    content = SiteContent({}, EMPTY_VITRINE, date(2026, 9, 30), "", "", circuits)
    data = {
        "previsao": {"dados_ate": "2026-09-30"},
        "ficha": {
            "inicio": "2025-10-01",
            "fim_exclusivo": "2026-10-01",
            "meses_fora": [],
            "rotulo": "outubro de 2025 a setembro de 2026",
        },
        "municipios": [{"codigo": "2304400", "distribuidoras": ["enel_ce"]}],
        "sem_ficha": [],
        "distribuidoras": [{"codigo": "enel_ce", "nome": "Enel CE", "notas": {}}],
    }
    pages = state_build.ce_pages(con, data, content, inputs, date(2026, 11, 12))
    assert set(pages) == {"enel_ce"}
    page = pages["enel_ce"]
    assert page["cabecalho"]["circuitos"] == 1 and page["cabecalho"]["consumidores"] == 100
    por_ano = {row["ano"]: row for row in page["dados"]["por_ano"]}
    assert sorted(por_ano) == [2024, 2026]
    # o trecho do alimentador Z não tem rede: fica fora dos mantidos
    assert por_ano[2026]["mantidos"] == 1 and por_ano[2026]["sem_circuito_unico"] == 1
    assert page["dados"]["retrato"] == "2026-11-12"
    assert page["modelo"]["semana"]["modelo"] == "J1"
    assert page["cidades"]["linhas"][0]["codigo"] == "2304400"
    assert page["serie"]["recente"]["atual"]["interrupcoes"] == 0.21  # 21 afetados / 100 UC


def test_ce_pages_need_the_holdout(tmp_path: Path) -> None:
    con = duckdb.connect()
    inputs = _ce_inputs(con, tmp_path)
    (tmp_path / "holdout.json").unlink()
    content = SiteContent({}, EMPTY_VITRINE, date(2026, 9, 30), "", "", pd.DataFrame())
    with pytest.raises(MissingInputError, match="holdout"):
        state_build.ce_pages(con, {}, content, inputs, None)


@pytest.mark.parametrize("name", ["historico.parquet", "recentes.parquet"])
def test_ce_pages_need_both_trechos_files(tmp_path: Path, name: str) -> None:
    # Sem o histórico, a série desde 2018 sairia com anos vazios sem aviso; sem os recentes,
    # o retrato e a qualidade sairiam de um ano antigo. A publicação para e o arquivo fica.
    con = duckdb.connect()
    inputs = _ce_inputs(con, tmp_path)
    (tmp_path / name).unlink()
    content = SiteContent({}, EMPTY_VITRINE, date(2026, 9, 30), "", "", pd.DataFrame())
    with pytest.raises(MissingInputError, match=name):
        state_build.ce_pages(con, {}, content, inputs, None)


def test_only_the_product_inputs_use_the_fit_cache() -> None:
    assert state_build.ce_site_inputs(True).fits == PRODUCT_FITS_DIR / "ce"
    assert state_build.ce_site_inputs(False).fits is None
    assert state_build.sp_site_inputs().fits == PRODUCT_FITS_DIR / "sp"
