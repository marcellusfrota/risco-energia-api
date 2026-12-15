"""Perfil das interrupções de uma distribuidora (dados sintéticos)."""

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from risco_energia_ce.profiling.columns import quote_literal
from risco_energia_ce.validation.interruption_profile import (
    agent_acronyms,
    cause_coverage,
    column_fill,
    feeder_overlap,
    last_month_with_volume,
    near_duplicates,
    publication_lag,
    schema_change,
    trechos_by_year,
)


def _trechos(path: Path) -> Path:
    pd.DataFrame(
        {
            "ano": [2025, 2025, 2026, 2026, 2026],
            "alimentador": ["A", "B", "A", "C", None],
            "municipio_ibge": [None, None, "3550308", None, "3550308"],
            "causa_grupo": ["Meio ambiente", "Inexistente", "TERCEIROS", None, "Terceiros"],
            "classe": ["nao_programada"] * 4 + ["programada"],
            "afetados": [10, 5, 200, 1, 3],
            "duracao_min": [30.0, -1.0, 60.0, 5.0, 10.0],
            "inicio": pd.to_datetime(
                ["2025-01-02", "2025-02-03", "2026-01-05", "2026-02-10", "2026-02-11"]
            ),
            "id_origem": [None, None, "X", "X", "Y"],
        }
    ).to_parquet(path)
    return path


def test_trechos_by_year_counts_nulls_and_invalid(tmp_path: Path) -> None:
    by_year = trechos_by_year(duckdb.connect(), _trechos(tmp_path / "t.parquet"))
    assert by_year["2025"]["trechos"] == 2
    assert by_year["2025"]["duracao_invalida"] == 1
    assert by_year["2026"]["sem_alimentador"] == 1
    assert by_year["2026"]["sem_municipio"] == 1
    assert by_year["2026"]["nao_programados"] == 2
    assert by_year["2025"]["codigo_repetido"] == 0  # sem id de linha, como no Ceará
    assert by_year["2026"]["codigo_repetido"] == 1


def test_feeder_overlap_between_years(tmp_path: Path) -> None:
    overlap = feeder_overlap(duckdb.connect(), _trechos(tmp_path / "t.parquet"), 2025, 2026)
    assert overlap == {"nos_dois": 1, "so_primeiro": 1, "so_segundo": 1}


def test_cause_coverage_lists_groups_outside_the_sheet(tmp_path: Path) -> None:
    result = cause_coverage(duckdb.connect(), _trechos(tmp_path / "t.parquet"), (2025, 2026))
    assert result["trechos"] == 4
    assert result["com_grupo_da_ficha"] == 2  # meio ambiente, terceiros
    assert result["sem_grupo"] == {"(vazio)": 1, "inexistente": 1}


def test_cause_coverage_ignores_accents_and_keeps_spellings(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    pd.DataFrame(
        {
            "ano": [2026, 2026, 2026],
            "classe": ["nao_programada"] * 3,
            "causa_grupo": ["Proprias do sistema", "Próprias do Sistema", "Nao Classificada"],
        }
    ).to_parquet(path)
    result = cause_coverage(duckdb.connect(), path, (2026,))
    assert (result["trechos"], result["com_grupo_da_ficha"], result["sem_grupo"]) == (3, 3, {})
    assert set(result["grafias"]) == {
        "Proprias do sistema",
        "Próprias do Sistema",
        "Nao Classificada",
    }


def test_last_month_with_volume_ignores_a_stray_record() -> None:
    monthly = {m: 100 + m for m in range(1, 10)} | {10: 1}
    assert last_month_with_volume(monthly) == 9
    assert last_month_with_volume({1: 5}) == 1
    assert last_month_with_volume({}) is None


def test_last_month_with_volume_survives_an_early_spike() -> None:
    # Janeiro inflado (quase duplicatas, CPFL Santa Cruz 2026) não pode cortar o ano.
    monthly = {1: 44518, 2: 3597, 3: 2710, 4: 3098, 5: 2839, 6: 3018, 7: 3473, 8: 3623}
    assert last_month_with_volume(monthly | {9: 5170, 10: 5302}) == 10


def test_near_duplicates_by_month(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    start = pd.Timestamp("2026-01-05 10:00")
    pd.DataFrame(
        {
            "ano": [2026] * 4,
            "alimentador": ["A", "A", "A", "B"],
            "inicio": [start, start, start, pd.Timestamp("2026-02-01")],
            "fim": [start + pd.Timedelta(hours=1)] * 3 + [pd.Timestamp("2026-02-01 01:00")],
            "afetados": [50, 50, 50, 10],
        }
    ).to_parquet(path)
    assert near_duplicates(duckdb.connect(), path) == {
        "2026-01": {"trechos": 3, "distintos": 1, "excesso": 2}
    }


def test_publication_lag_counts_days_after_last_complete_month(tmp_path: Path) -> None:
    lag = publication_lag(
        duckdb.connect(), _trechos(tmp_path / "t.parquet"), 2026, date(2026, 3, 15)
    )
    assert lag["ultimo_mes_com_volume"] == 2
    assert lag["atraso_dias"] == 15  # 28/02 → 15/03


def test_agent_acronyms_are_trimmed(tmp_path: Path) -> None:
    path = tmp_path / "e.parquet"
    duckdb.connect().execute(
        "COPY (SELECT 'ESS  ' AS SigAgente, '07282377000120' AS NumCPFCNPJ) "
        f"TO {quote_literal(path.as_posix())} (FORMAT parquet)"
    )
    assert agent_acronyms(duckdb.connect(), path) == ["ESS"]


def test_column_fill_and_schema_change(tmp_path: Path) -> None:
    con = duckdb.connect()
    old, new = tmp_path / "old.parquet", tmp_path / "new.parquet"
    con.execute(
        "COPY (SELECT * FROM (VALUES ('a', NULL), ('b', 'x')) t(SigAgente, DscCausa)) "
        f"TO {quote_literal(old.as_posix())} (FORMAT parquet)"
    )
    con.execute(
        "COPY (SELECT 'a' AS SigAgente, 1 AS CodInterrupcao) "
        f"TO {quote_literal(new.as_posix())} (FORMAT parquet)"
    )
    assert column_fill(con, old) == {"SigAgente": 1.0, "DscCausa": 0.5}
    change = schema_change(con, old, new)
    assert change["esquema"]["only_old"] == ["DscCausa"]
    assert change["esquema"]["only_new"] == ["CodInterrupcao"]
    assert change["preenchimento"]["depois"] == {"SigAgente": 1.0, "CodInterrupcao": 1.0}
