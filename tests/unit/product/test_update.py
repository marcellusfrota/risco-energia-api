"""Rotina diária do produto (D-036): catálogo, plano, estado, trava e troca de pastas."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import pytest

from risco_energia_ce.errors import CatalogFormatError, DataSchemaError, SnapshotRejectedError
from risco_energia_ce.ingestion.download import DownloadRecord
from risco_energia_ce.normalization.schema_map import schema_for
from risco_energia_ce.product.update import (
    SourceVersion,
    UpdateInProgressError,
    UpdateLock,
    YearState,
    append_run,
    bootstrap_state,
    catalog_versions,
    ensure_usable_snapshot,
    is_same_version,
    last_run,
    load_state,
    panel_end,
    plan_update,
    replace_dir,
    save_state,
    snapshot_from_state,
    snapshot_of,
    superseded_files,
    version_filename,
)
from risco_energia_ce.profiling.columns import quote_ident, quote_literal
from risco_energia_ce.sources.models import (
    CatalogResource,
    Evidence,
    ManifestResource,
    Role,
    Selection,
    SourceEntry,
    SourcesManifest,
)
from risco_energia_ce.validation.raw_snapshot import required_columns

BASE = "https://exemplo.invalid/interrupcoes"


def _res(
    name: str, fmt: str, size: int | None = 100, lm: str | None = "2026-11-12T17:36:38"
) -> CatalogResource:
    return CatalogResource(
        resource_id=f"id-{name}",
        name=name,
        format=fmt,
        url=f"{BASE}/{name}",
        size_bytes=size,
        last_modified=lm,
    )


def _state(year: int, size: int | None, lm: str | None = "2026-11-12T17:36:38") -> YearState:
    return YearState(
        year=year,
        url=f"{BASE}/{year}.parquet",
        size_bytes=size,
        last_modified=lm,
        sha256="0" * 64,
        raw_path=f"data/raw/{year}.parquet",
        extract_path=f"data/interim/{year}.parquet",
    )


def _version(year: int, size: int | None, lm: str | None = "2026-11-12T17:36:38") -> SourceVersion:
    return SourceVersion(year, f"{BASE}/{year}.parquet", size, lm)


def test_catalog_versions_keeps_one_parquet_per_year() -> None:
    resources = [
        _res("interrupcoes-energia-eletrica-2025.parquet", "PARQUET", 425),
        _res("interrupcoes-energia-eletrica-2025.zip", "ZIP", 500),
        _res("interrupcoes-energia-eletrica-2026.parquet", "PARQUET", 279),
        _res("Dicionário de dados (dados a partir de jan/2026)", "PDF"),
        _res("interrupcoes-energia-eletrica.parquet", "PARQUET"),  # sem ano: ignorado
    ]
    versions = catalog_versions(resources)
    assert sorted(versions) == [2025, 2026]
    assert versions[2025].size_bytes == 425
    assert versions[2026].url.endswith("2026.parquet")


def test_catalog_versions_rejects_two_files_for_one_year() -> None:
    resources = [
        _res("interrupcoes-2026.parquet", "PARQUET"),
        _res("interrupcoes-energia-2026.parquet", "PARQUET"),
    ]
    with pytest.raises(CatalogFormatError):
        catalog_versions(resources)


def test_same_version_follows_size_not_date() -> None:
    # A ANEEL republica todos os anos de uma vez: a data muda, o conteúdo não.
    assert is_same_version(_state(2025, 100, "2026-11-12"), _version(2025, 100, "2026-12-15"))
    assert not is_same_version(_state(2026, 100), _version(2026, 120))
    # Sem tamanho no catálogo, a data decide.
    assert is_same_version(_state(2026, 100, "A"), _version(2026, None, "A"))
    assert not is_same_version(_state(2026, 100, "A"), _version(2026, None, "B"))


def test_plan_update_lists_changes_new_and_missing_years() -> None:
    state = {2025: _state(2025, 425), 2026: _state(2026, 279)}
    catalog = {2025: _version(2025, 425), 2026: _version(2026, 310), 2027: _version(2027, 5)}
    plan = plan_update(state, catalog, (2025, 2026))
    assert plan.changed == (2026,)
    assert plan.new_years == (2027,)
    assert plan.missing == ()

    plan = plan_update({2025: _state(2025, 425)}, {2026: _version(2026, 279)}, (2025, 2026))
    assert plan.changed == (2026,)  # ano sem estado entra como mudança
    assert plan.missing == (2025,)
    assert plan.new_years == ()


def test_version_filename_is_unique_per_version() -> None:
    a = version_filename(_version(2026, 279, "2026-11-12T17:36:38.347477"))
    b = version_filename(_version(2026, 310, "2026-11-12T17:36:38.347477"))
    assert a == "interrupcoes_2026_20261112173638_279.parquet"
    assert a != b
    assert version_filename(_version(2026, None, None)) == (
        "interrupcoes_2026_semdata_semtamanho.parquet"
    )


def test_panel_end_is_the_day_after_the_last_published_day() -> None:
    assert panel_end(date(2026, 9, 30)) == date(2026, 10, 1)


def test_state_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "estado.json"
    assert load_state(path) == {}
    state = {2026: _state(2026, 279), 2025: _state(2025, 425)}
    save_state(state, path)
    assert load_state(path) == state
    assert not path.with_name("estado.json.tmp").exists()


def test_runs_log_returns_the_last_run(tmp_path: Path) -> None:
    path = tmp_path / "execucoes.jsonl"
    assert last_run(path) is None
    append_run({"codigo_saida": 2}, path)
    append_run({"codigo_saida": 0, "avisos": ["2027 apareceu"]}, path)
    assert last_run(path) == {"codigo_saida": 0, "avisos": ["2027 apareceu"]}
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


def test_lock_blocks_a_second_run_and_is_released(tmp_path: Path) -> None:
    path = tmp_path / "update.lock"
    now = datetime(2026, 12, 4, 10, tzinfo=UTC)
    with UpdateLock(path, timedelta(hours=6), now):
        assert path.exists()
        with pytest.raises(UpdateInProgressError):
            UpdateLock(path, timedelta(hours=6), now + timedelta(hours=1)).__enter__()
    assert not path.exists()


def test_lock_replaces_a_stale_lock(tmp_path: Path) -> None:
    path = tmp_path / "update.lock"
    path.write_text(f"123 {datetime(2026, 12, 4, 1, tzinfo=UTC).isoformat()}\n", encoding="utf-8")
    with UpdateLock(path, timedelta(hours=6), datetime(2026, 12, 4, 10, tzinfo=UTC)):
        assert path.read_text(encoding="utf-8").split()[1].startswith("2026-12-04T10")
    assert not path.exists()


def test_replace_dir_swaps_and_removes_the_old_site(tmp_path: Path) -> None:
    final, new = tmp_path / "site", tmp_path / "site.novo"
    final.mkdir()
    (final / "index.html").write_text("velho", encoding="utf-8")
    new.mkdir()
    (new / "index.html").write_text("novo", encoding="utf-8")
    replace_dir(new, final)
    assert (final / "index.html").read_text(encoding="utf-8") == "novo"
    assert not new.exists()
    assert not (tmp_path / "site.anterior").exists()


def test_replace_dir_when_there_is_no_site_yet(tmp_path: Path) -> None:
    final, new = tmp_path / "site", tmp_path / "site.novo"
    new.mkdir()
    replace_dir(new, final)
    assert final.is_dir()


def test_superseded_files_only_touch_old_versions_in_the_product_folder(tmp_path: Path) -> None:
    raw = tmp_path / "data" / "produto" / "raw"
    raw.mkdir(parents=True)
    current = raw / "interrupcoes_2026_20261215000000_310.parquet"
    old = raw / "interrupcoes_2026_20261112173638_279.parquet"
    for p in (current, old):
        p.write_bytes(b"x")
    state = {
        2026: YearState(
            2026, "u", 310, "d", "0" * 64, current.relative_to(tmp_path).as_posix(), "e"
        )
    }
    assert superseded_files(state, raw, tmp_path) == [old]
    assert superseded_files(state, tmp_path / "nada", tmp_path) == []


def _manifest(years: tuple[int, ...]) -> SourcesManifest:
    resources = [
        ManifestResource(
            resource_id=f"r{y}",
            name=f"interrupcoes-energia-eletrica-{y}.parquet",
            format="PARQUET",
            role=Role.DATA,
            year=y,
            reference_date=None,
            url=f"{BASE}/{y}.parquet",
            size_bytes_catalog=100 + y,
            last_modified="2026-11-12T17:36:38",
            selection=Selection.SELECTED,
            http=None,
        )
        for y in years
    ]
    source = SourceEntry(
        source_id="aneel_interrupcoes",
        title="Interrupções",
        catalog="ckan",
        catalog_url=BASE,
        license="ODbL",
        discovery_method="teste",
        evidence=Evidence.CONFIRMED_IN_DATA,
        resources=resources,
    )
    return SourcesManifest("2026-12-04T00:00:00Z", "teste", 5, [source])


def _records(years: tuple[int, ...]) -> dict[str, DownloadRecord]:
    return {
        f"r{y}": DownloadRecord(
            source_id="aneel_interrupcoes",
            resource_id=f"r{y}",
            name=f"interrupcoes-energia-eletrica-{y}.parquet",
            url=f"{BASE}/{y}.parquet",
            path=f"data/raw/aneel_interrupcoes/{y}.parquet",
            size_bytes=100 + y,
            sha256=str(y) * 16,
            downloaded_at="2026-11-30T13:09:09Z",
        )
        for y in years
    }


def test_bootstrap_state_reuses_the_research_downloads(tmp_path: Path) -> None:
    interim = tmp_path / "data" / "interim"
    interim.mkdir(parents=True)
    for y in (2025, 2026):
        (interim / f"interrupcoes_enel_ce_{y}.parquet").write_bytes(b"x")

    state = bootstrap_state(
        _manifest((2025, 2026)),
        _records((2025, 2026)),
        (2025, 2026),
        lambda y: interim / f"interrupcoes_enel_ce_{y}.parquet",
        tmp_path,
    )
    assert sorted(state) == [2025, 2026]
    assert state[2026].size_bytes == 2126
    assert state[2026].raw_path == "data/raw/aneel_interrupcoes/2026.parquet"
    assert state[2026].extract_path == "data/interim/interrupcoes_enel_ce_2026.parquet"
    assert state[2026].sha256 == "2026" * 16


def test_bootstrap_state_requires_the_research_extract(tmp_path: Path) -> None:
    with pytest.raises(DataSchemaError):
        bootstrap_state(
            _manifest((2026,)),
            _records((2026,)),
            (2026,),
            lambda y: tmp_path / f"ausente_{y}.parquet",
            tmp_path,
        )


def _snapshot(path: Path, columns: list[str], rows: int) -> Path:
    con = duckdb.connect()
    select = ", ".join(f"'x' AS {quote_ident(c)}" for c in columns)
    con.execute(
        f"COPY (SELECT {select} FROM range({rows})) TO {quote_literal(path.as_posix())} "
        "(FORMAT parquet)"
    )
    return path


def test_usable_snapshot_passes(tmp_path: Path) -> None:
    raw = _snapshot(tmp_path / "ok.parquet", sorted(required_columns(schema_for(2026))), 3)
    assert ensure_usable_snapshot(duckdb.connect(), raw, 2026).rows == 3


def test_empty_snapshot_is_rejected(tmp_path: Path) -> None:
    raw = _snapshot(tmp_path / "vazio.parquet", sorted(required_columns(schema_for(2026))), 0)
    with pytest.raises(SnapshotRejectedError, match="0 linhas"):
        ensure_usable_snapshot(duckdb.connect(), raw, 2026)


def test_snapshot_with_missing_columns_is_rejected(tmp_path: Path) -> None:
    columns = sorted(required_columns(schema_for(2026)))
    raw = _snapshot(tmp_path / "leiaute.parquet", columns[1:], 5)
    with pytest.raises(SnapshotRejectedError, match=columns[0]):
        ensure_usable_snapshot(duckdb.connect(), raw, 2026)


def test_snapshot_of_matches_by_size(tmp_path: Path) -> None:
    raw = tmp_path / "r.parquet"
    raw.write_bytes(b"12345")
    assert snapshot_of(raw, [(4, "2026-11-12T17:36:38"), (5, "2026-12-14T12:50:41")]) == date(
        2026, 12, 14
    )
    assert snapshot_of(raw, [(4, "2026-11-12T17:36:38")]) is None
    assert snapshot_of(raw, [(5, None)]) is None
    assert snapshot_of(raw, [(5, None), (5, "2026-12-14")]) == date(2026, 12, 14)


def _entry(size: int | None, last_modified: str | None) -> YearState:
    return YearState(2026, "u", size, last_modified, "s", "raw/r.parquet", "ext/r.parquet")


def test_snapshot_from_state_uses_entry_date_without_the_file(tmp_path: Path) -> None:
    absent = tmp_path / "r.parquet"
    assert snapshot_from_state(absent, _entry(5, "2026-12-14T12:50:41"), []) == date(2026, 12, 14)
    assert snapshot_from_state(absent, _entry(5, None), []) is None


def test_snapshot_from_state_matches_snapshot_of_when_the_file_exists(tmp_path: Path) -> None:
    raw = tmp_path / "r.parquet"
    raw.write_bytes(b"12345")
    stale = _entry(4, "2026-11-12T17:36:38")
    manifest = [(5, "2026-12-14T12:50:41")]
    # O estado pode ter ficado para trás do arquivo em disco: aí vale o manifesto.
    assert snapshot_from_state(raw, stale, manifest) == date(2026, 12, 14)
    assert snapshot_from_state(raw, stale, []) is None
