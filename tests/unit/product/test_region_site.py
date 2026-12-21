"""Montagem de SP: universo publicado, distribuidoras por cidade, campos do esquema 2 e a
página de cada distribuidora (esquema 3)."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import pytest

from risco_energia_ce.product import region_site
from risco_energia_ce.product.live_fit import LiveFit
from risco_energia_ce.product.region_forecast import region_forecast_live
from risco_energia_ce.product.region_product import RegionProductPaths, write_distributor_inputs
from risco_energia_ce.product.region_site import (
    RegionSiteInputs,
    finish_region_data,
    merge_missing,
    municipality_distributors,
    published_mapping,
    region_forecasts,
    region_pages,
)
from risco_energia_ce.profiling.columns import quote_literal
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import SP, Distributor, Region
from tests.unit.product.test_region_forecast import LAST, _write
from tests.unit.product.trechos_fixture import write_trechos

CIRCUITS_MUNICIPALITY = pd.DataFrame(
    {
        "distribuidora": ["elektro", "cpfl_piratininga", "elektro"],
        "alimentador": ["MAI21", "MAI21", "X1"],
        "uc_total": [100, 300, 50],
        "municipio_ibge": ["3500105", "3500105", "3599999"],
    }
)


def test_published_mapping_keeps_passing_cities_with_qualified_keys() -> None:
    out = published_mapping(CIRCUITS_MUNICIPALITY, {"3500105"})
    assert list(out["alimentador"]) == ["cpfl_piratininga|MAI21", "elektro|MAI21"]
    assert set(out["municipio_ibge"]) == {"3500105"}


def test_distributors_of_a_city_follow_the_number_of_customers() -> None:
    c = CIRCUITS_MUNICIPALITY.rename(columns={"alimentador": "codigo"})
    assert municipality_distributors(c) == {
        "3500105": ["cpfl_piratininga", "elektro"],
        "3599999": ["elektro"],
    }


def test_merge_missing_unions_frozen_and_measured_months() -> None:
    frozen = {"cpfl_piratininga": (date(2022, 6, 1), date(2026, 9, 1))}
    measured = {"cpfl_piratininga": (date(2026, 9, 1),), "elektro": (date(2026, 10, 1),)}
    assert merge_missing(frozen, measured) == {
        "cpfl_piratininga": (date(2022, 6, 1), date(2026, 9, 1)),
        "elektro": (date(2026, 10, 1),),
    }


def test_finish_adds_state_fields_and_nulls_the_rainy_season() -> None:
    data: dict[str, Any] = {
        "quadra": None,
        "estado": {"frac_quadra_chuvosa": 0.4},
        "municipios": [
            {
                "codigo": "3500105",
                "frac_quadra_chuvosa": 0.3,
                "lista_circuitos": [{"codigo": "elektro|MAI21", "uc": 100}],
            },
        ],
    }
    names = {"3500105": "Adamantina", "3599999": "Outra"}
    localizable = pd.DataFrame(
        {
            "municipio_ibge": ["3599999"],
            "trechos": [4],
            "passa": [False],
            "distribuidoras": ["elektro"],
        }
    )
    out = finish_region_data(data, SP, None, {"3500105": ["elektro"]}, names, localizable)
    assert out["uf"] == {"sigla": "SP", "nome": "São Paulo"}
    assert out["estado"]["frac_quadra_chuvosa"] is None
    m = out["municipios"][0]
    assert m["frac_quadra_chuvosa"] is None and m["distribuidoras"] == ["elektro"]
    assert m["lista_circuitos"] == [{"codigo": "MAI21", "distribuidora": "elektro", "uc": 100}]
    assert out["sem_ficha"][0]["motivo"] == "dados_incompletos"
    assert [d["codigo"] for d in out["distribuidoras"]] == [d.slug for d in SP.distributors]


ONE = Region(
    code="xx",
    name="Teste",
    ibge_prefix="35",
    metric_crs="EPSG:31983",
    capital_ibge="3550308",
    distributors=(Distributor("x", "X", "0" * 14, "X", "X", public_name="X"),),
)
GOOD = {
    "brier_skill_vs_B0": 0.1,
    "brier_dif_vs_B0_ic95": [-0.04, -0.02],
    "ece": 0.01,
    "roc_auc": 0.8,
}


def test_region_pages_read_the_current_files(tmp_path: Path) -> None:
    con = duckdb.connect()
    paths = RegionProductPaths(tmp_path / "xx")
    paths.current.mkdir(parents=True)
    trechos = write_trechos(
        con,
        tmp_path / "t.parquet",
        [
            {"inicio": "2025-03-05 08:00", "municipio_ibge": "3550308", "afetados": 10},
            {"inicio": "2026-02-05 08:00", "municipio_ibge": "3550308", "duracao_min": 300.0},
        ],
    )
    per_year = {
        y: {"lidos": 1, "quase_duplicados": 0, "sem_circuito_unico": 0, "mantidos": 1}
        for y in ("2025", "2026")
    }
    write_distributor_inputs(con, trechos, per_year, paths, paths.current, "x", "35", None)
    geo = quote_literal(paths.circuits_geo(paths.current, "x").as_posix())
    con.execute(f"COPY (SELECT 'A' AS CTMT, 100 AS uc_total) TO {geo} (FORMAT parquet)")
    data = {
        "previsao": {"dados_ate": "2026-10-31"},
        "ficha": {
            "inicio": "2026-01-01",
            "fim_exclusivo": "2026-11-01",
            "meses_fora": ["2026-09-01"],
            "rotulo": "janeiro a outubro de 2026",
        },
        "municipios": [{"codigo": "3550308", "distribuidoras": ["x"]}],
        "sem_ficha": [],
        "distribuidoras": [{"codigo": "x", "nome": "X", "notas": {"semana": [], "mes": []}}],
    }
    holdout = {
        "configuracao": {"modelos_produto": {"semana": "J1D", "mes": "J1D"}},
        "gate": {
            "criterios": {
                "ece_max": {"semana": 0.03, "mes": 0.05},
                "roc_auc_min": 0.7,
                "ic_do_ganho_exigido_em": ["semana"],
            }
        },
        "por_distribuidora": {h: {"x": {"validacao": {"J1D": GOOD}}} for h in ("semana", "mes")},
    }
    (tmp_path / "h.json").write_text(json.dumps(holdout), encoding="utf-8")
    inputs = RegionSiteInputs(ONE, paths, RegionPaths(ONE), tmp_path / "h.json", {}, None)
    circuits = pd.DataFrame(
        {
            "distribuidora": ["x"],
            "municipio_ibge": ["3550308"],
            "uc_total": [100],
            "uc_horas": [50.0],
        }
    )
    pages = region_pages(con, data, inputs, circuits, {"x": (date(2024, 6, 1),)}, holdout)
    assert set(pages) == {"x"} and pages["x"]["cabecalho"]["circuitos"] == 1
    page = pages["x"]
    assert page["dados"]["meses_sem_dado"] == ["2024-06-01"]
    assert [row["ano"] for row in page["dados"]["por_ano"]] == [2025, 2026]
    assert page["carater"]["duracao"]["mediana_min"] == 300
    assert page["cidades"]["media_horas"] == 0.5
    assert page["modelo"]["mes"]["modelo"] == "J1D"


SP_STARTS = {"semana": date(2026, 3, 31), "mes": date(2026, 4, 1)}


def _write_panels(folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True)
    return _write(folder)


def _no_training(*args: object, **kwargs: object) -> LiveFit:
    raise AssertionError("treinou de novo")


def test_region_forecasts_reuse_the_saved_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    panels, fits = _write_panels(tmp_path / "paineis"), tmp_path / "modelos"
    first = region_forecasts(panels, SP_STARTS, LAST, {}, fits)
    for h in ("semana", "mes"):  # cada horizonte com o seu ajuste e a sua janela
        live = region_forecast_live(panels, h, SP_STARTS[h], LAST, {})
        assert first[h]["probabilidade"].to_list() == live["probabilidade"].to_list()
    monkeypatch.setattr(region_site, "region_fit_live", _no_training)
    again = region_forecasts(panels, SP_STARTS, LAST, {}, fits)
    for h in ("semana", "mes"):
        pd.testing.assert_frame_equal(first[h], again[h], check_exact=True)


def test_region_forecasts_retrain_when_a_month_goes_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    panels, fits = _write_panels(tmp_path / "paineis"), tmp_path / "modelos"
    calls: list[str] = []
    real = region_site.region_fit_live

    def counting(*args: Any, **kwargs: Any) -> LiveFit:
        calls.append(str(args[1]))
        return real(*args, **kwargs)

    monkeypatch.setattr(region_site, "region_fit_live", counting)
    gone = {"y": (date(2026, 1, 1),)}
    region_forecasts(panels, SP_STARTS, LAST, {}, fits)
    region_forecasts(panels, SP_STARTS, LAST, gone, fits)
    region_forecasts(panels, SP_STARTS, LAST, gone, fits)
    assert sorted(calls) == ["mes", "mes", "semana", "semana"]
