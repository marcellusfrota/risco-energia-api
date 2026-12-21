"""Peças dos dados do produto de SP: história + anos novos, chaves da ficha, extratos velhos."""

from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pytest

from risco_energia_ce.config import PRODUCT_SP_MEMORY_LIMIT, PRODUCT_SP_THREADS
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.product import region_product
from risco_energia_ce.product.distributor_quality import quality_record
from risco_energia_ce.product.region_product import (
    ProductVersion,
    RegionProductPaths,
    history_and_recent,
    load_distributor_quality,
    load_product_version,
    product_connection,
    remove_stale_extracts,
    write_distributor_inputs,
    write_product_version,
    write_sheet_inputs,
)
from risco_energia_ce.profiling.columns import parquet_relation, quote_literal
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import SP
from tests.unit.product.trechos_fixture import write_trechos


def _parquet(con: duckdb.DuckDBPyConnection, path: Path, sql: str) -> Path:
    con.execute(f"COPY ({sql}) TO {quote_literal(path.as_posix())} (FORMAT parquet)")
    return path


def test_history_keeps_only_years_before_the_new_ones(tmp_path: Path) -> None:
    con = duckdb.connect()
    history = _parquet(
        con,
        tmp_path / "h.parquet",
        "SELECT * FROM (VALUES ('2024:1', 2024), ('2025:1', 2025)) v(trecho_id, ano)",
    )
    recent = _parquet(
        con,
        tmp_path / "r.parquet",
        "SELECT * FROM (VALUES ('2025:9', 2025), ('2026:1', 2026)) v(trecho_id, ano)",
    )
    out = tmp_path / "t.parquet"
    history_and_recent(con, history, recent, 2025, out)
    rows = con.execute(f"SELECT trecho_id FROM {parquet_relation(out)} ORDER BY 1").fetchall()
    assert [r[0] for r in rows] == ["2024:1", "2025:9", "2026:1"]


def test_sheet_inputs_carry_the_qualified_key(tmp_path: Path) -> None:
    con = duckdb.connect()
    trechos, geo = {}, {}
    for slug in ("elektro", "cpfl_piratininga"):
        trechos[slug] = _parquet(
            con, tmp_path / f"t_{slug}.parquet", "SELECT 'MAI21' AS alimentador, 5 AS afetados"
        )
        geo[slug] = _parquet(
            con, tmp_path / f"g_{slug}.parquet", "SELECT 'MAI21' AS CTMT, 100 AS uc_total"
        )
    t_out, c_out = tmp_path / "ficha_t.parquet", tmp_path / "ficha_c.parquet"
    write_sheet_inputs(con, trechos, geo, t_out, c_out)
    assert con.execute(
        f"SELECT distribuidora, alimentador FROM {parquet_relation(t_out)} ORDER BY 1"
    ).fetchall() == [("cpfl_piratininga", "cpfl_piratininga|MAI21"), ("elektro", "elektro|MAI21")]
    assert con.execute(
        f"SELECT CTMT, uc_total FROM {parquet_relation(c_out)} ORDER BY 1"
    ).fetchall() == [("cpfl_piratininga|MAI21", 100), ("elektro|MAI21", 100)]


def test_product_version_round_trip(tmp_path: Path) -> None:
    paths = RegionProductPaths(tmp_path)
    paths.current.mkdir(parents=True)
    version = ProductVersion(
        date(2026, 10, 31),
        {"cpfl_piratininga": (date(2026, 9, 1),), "elektro": ()},
        {"2026": "interrupcoes_2026_x.parquet"},
    )
    write_product_version(paths.info(paths.current), version)
    assert load_product_version(paths) == version


def test_stale_extracts_are_removed(tmp_path: Path) -> None:
    paths = RegionProductPaths(tmp_path)
    raw = {2026: tmp_path / "raw" / "interrupcoes_2026_novo.parquet"}
    keep = paths.extract("elektro", raw[2026])
    old = keep.with_name("interrupcoes_2026_velho.parquet")
    for p in (keep, old):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    removed = remove_stale_extracts(paths, SP, raw)
    assert removed == [old] and keep.exists() and not old.exists()


def test_each_distributor_gets_its_own_connection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Com uma conexão só, as tabelas temporárias de uma distribuidora ficavam na memória
    # durante a seguinte e o DuckDB as despejava no disco (2026-12-16).
    opened: list[_FakeConnection] = []
    used: dict[str, _FakeConnection] = {}
    limits: list[tuple[str, int]] = []

    def fake_connect(memory_limit: str, threads: int) -> _FakeConnection:
        limits.append((memory_limit, threads))
        opened.append(_FakeConnection())
        return opened[-1]

    def fake_build(con: Any, d: Any, *_: Any) -> tuple[date, ...]:
        assert not con.closed
        used[d.slug] = con
        return ()

    raw = {2026: tmp_path / "raw" / "a.parquet"}
    monkeypatch.setattr(region_product, "connect", fake_connect)
    monkeypatch.setattr(region_product, "_distributor_product", fake_build)
    monkeypatch.setattr(
        region_product,
        "_extracts",
        lambda con, region, raw_by_year, paths: {
            d.slug: {2026: raw[2026]} for d in SP.distributors
        },
    )
    monkeypatch.setattr(region_product, "competence_until", lambda con, ex: date(2026, 10, 31))
    monkeypatch.setattr(region_product, "write_sheet_inputs", lambda *a: None)
    region_product.rebuild_region_product(
        duckdb.connect(),
        SP,
        RegionPaths(SP),
        raw,
        RegionProductPaths(tmp_path / "sp"),
        (),
        date(2026, 12, 16),
    )
    assert list(used) == [d.slug for d in SP.distributors]
    assert len({id(c) for c in used.values()}) == len(SP.distributors)
    assert all(c.closed for c in opened)
    assert set(limits) == {(PRODUCT_SP_MEMORY_LIMIT, PRODUCT_SP_THREADS)}


def test_rebuild_passes_snapshot_and_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    received: dict[str, tuple[Any, ...]] = {}

    def fake_build(con: Any, d: Any, *args: Any) -> tuple[date, ...]:
        received[d.slug] = args[-2:]
        return ()

    raw = {2026: tmp_path / "raw" / "a.parquet"}
    monkeypatch.setattr(region_product, "connect", lambda *a: _FakeConnection())
    monkeypatch.setattr(region_product, "_distributor_product", fake_build)
    monkeypatch.setattr(
        region_product,
        "_extracts",
        lambda con, region, raw_by_year, paths: {
            d.slug: {2026: raw[2026]} for d in SP.distributors
        },
    )
    monkeypatch.setattr(region_product, "competence_until", lambda con, ex: date(2026, 10, 31))
    monkeypatch.setattr(region_product, "write_sheet_inputs", lambda *a: None)
    region_product.rebuild_region_product(
        duckdb.connect(),
        SP,
        RegionPaths(SP),
        raw,
        RegionProductPaths(tmp_path / "sp"),
        (),
        date(2026, 12, 16),
        snapshot=date(2026, 12, 14),
    )
    assert list(received) == [d.slug for d in SP.distributors]
    assert set(received.values()) == {("35", date(2026, 12, 14))}


def test_distributor_inputs_are_written_and_read_back(tmp_path: Path) -> None:
    con = duckdb.connect()
    paths = RegionProductPaths(tmp_path / "sp")
    trechos = write_trechos(
        con,
        tmp_path / "t.parquet",
        [
            {"inicio": "2026-01-05 08:00", "municipio_ibge": "3550308", "afetados": 30},
            {"inicio": "2026-02-05 08:00", "municipio_ibge": "3550308", "duracao_min": 300.0},
            {"inicio": "2026-02-05 09:00", "classe": "programada"},
        ],
    )
    per_year = {"2026": {"lidos": 3, "quase_duplicados": 0, "sem_circuito_unico": 1, "mantidos": 2}}
    rows = write_distributor_inputs(
        con, trechos, per_year, paths, paths.current, "x", "35", date(2026, 12, 14)
    )
    assert rows == {"horas": 3, "duracoes": 2}
    assert paths.distributor_hours(paths.current, "x").name == "distribuidora_horas_x.parquet"
    assert paths.distributor_durations(paths.current, "x").exists()
    quality = paths.distributor_quality(paths.current, "x")
    assert quality.name == "distribuidora_qualidade_x.json"
    assert quality.read_bytes().count(b"\r") == 0
    expected = quality_record(con, [trechos], per_year, "35", date(2026, 12, 14), 2018)
    assert load_distributor_quality(paths, "x") == expected
    with pytest.raises(MissingInputError, match="rebuild"):
        load_distributor_quality(paths, "y")


def test_product_connection_uses_the_smaller_limits() -> None:
    # Com 4 GB e 6 fios a montagem de SP passava da RAM livre e o Windows esticava o arquivo
    # de paginação no C: (2026-12-16).
    con = product_connection()
    threads = con.execute("SELECT current_setting('threads')").fetchone()
    assert threads is not None and threads[0] == PRODUCT_SP_THREADS
    limit = con.execute("SELECT current_setting('memory_limit')").fetchone()
    expected = con.execute(
        f"SET memory_limit = {quote_literal(PRODUCT_SP_MEMORY_LIMIT)}; "
        "SELECT current_setting('memory_limit')"
    ).fetchone()
    assert limit == expected


class _FakeConnection:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True
