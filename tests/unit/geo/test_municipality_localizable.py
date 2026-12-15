from pathlib import Path

import duckdb
import pandas as pd
import pytest

from risco_energia_ce.geo.municipality_localizable import (
    localizable_by_municipality,
    localizable_summary,
)


def _audit(path: Path, rows: list[tuple[int, str | None, str]]) -> Path:
    pd.DataFrame(rows, columns=["ano", "municipio_ibge", "status"]).to_parquet(path, index=False)
    return path


@pytest.fixture
def audits(tmp_path: Path) -> dict[str, Path]:
    # 3500001: 100 trechos entre as duas distribuidoras, 1 sem circuito -> 99% (passa).
    # 3500002: 10 trechos, 1 sem circuito -> 90% (não passa).
    # 3500003: 100 trechos com circuito, 2 sem geometria -> 98% com geometria (não passa).
    a = [(2026, "3500001", "match")] * 60 + [(2026, "3500001", "sem_match")]
    a += [(2026, "3500002", "match")] * 9 + [(2026, "3500002", "sem_match")]
    a += [(2026, "3100001", "sem_match"), (2026, None, "sem_match"), (2025, "3500002", "match")]
    b = [(2026, "3500001", "match")] * 39
    b += [(2026, "3500003", "match")] * 98 + [(2026, "3500003", "match_sem_geometria")] * 2
    return {
        "dist_a": _audit(tmp_path / "a.parquet", a),
        "dist_b": _audit(tmp_path / "b.parquet", b),
    }


def test_shares_add_distributors_and_skip_other_states(audits: dict[str, Path]) -> None:
    table = localizable_by_municipality(duckdb.connect(), audits, "35", year=2026)

    rows = table.set_index("municipio_ibge")
    assert list(rows.index) == ["3500001", "3500002", "3500003"]
    assert rows.loc["3500001", "trechos"] == 100
    assert rows.loc["3500001", "distribuidoras"] == "dist_a,dist_b"
    assert rows.loc["3500001", "parcela_localizavel"] == pytest.approx(0.99)
    assert rows.loc["3500002", "trechos"] == 10  # o trecho de 2025 não conta
    assert rows.loc["3500003", "parcela_localizavel"] == pytest.approx(1.0)
    assert rows.loc["3500003", "parcela_com_geometria"] == pytest.approx(0.98)
    assert rows["passa"].tolist() == [True, False, False]


def test_summary_counts_own_sheets_consumers_and_capital(audits: dict[str, Path]) -> None:
    table = localizable_by_municipality(duckdb.connect(), audits, "35", year=2026)
    coverage = [
        {"municipio_ibge": "3500001", "nome": "A", "classe": "ficha_propria", "uc_total": 1000},
        {"municipio_ibge": "3500002", "nome": "B", "classe": "ficha_propria", "uc_total": 300},
        {
            "municipio_ibge": "3500003",
            "nome": "C",
            "classe": "atendido_por_vizinhos",
            "uc_total": 0,
        },
        {"municipio_ibge": "3500004", "nome": "D", "classe": "ficha_propria", "uc_total": 50},
    ]

    summary = localizable_summary(table, coverage, capital_ibge="3500001")

    assert summary["ficha_propria"] == {
        "municipios": 3,
        "passam": 1,
        "sem_trechos_no_ano": 1,
        "uc_total": 1350,
        "uc_que_passam": 1000,
    }
    assert summary["capital"]["passa"] is True
    assert summary["por_distribuidora"] == {
        "dist_a": {"municipios": 2, "passam": 1},
        "dist_b": {"municipios": 2, "passam": 1},
    }
    assert [r["municipio_ibge"] for r in summary["abaixo_do_limiar"]] == ["3500002"]


def test_requires_at_least_one_audit() -> None:
    with pytest.raises(ValueError):
        localizable_by_municipality(duckdb.connect(), {}, "35")
