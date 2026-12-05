"""Perspectiva da quadra: horas por município, sensibilidade, cenários e validação."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.product.season_outlook import (
    STATE,
    Sensitivity,
    baseline,
    build_outlook,
    climate_anomalies,
    climate_scenarios,
    extrapolation,
    fit_beta,
    fit_sensitivities,
    history,
    leave_one_out,
    mechanism_changes,
    monthly_anomalies,
    municipal_quadra_hours,
    per_customer,
    scenario_hours,
)
from risco_energia_ce.validation.enso_mechanisms import MECHANISMS


def _trechos(tmp_path: Path) -> Path:
    path = tmp_path / "trechos.parquet"
    pd.DataFrame(
        {
            "alimentador": ["A1", "A2", "A9", "A1", "A1", "A1"],
            "inicio": pd.to_datetime(
                [
                    "2020-03-01 10:00",  # raios em 001: 10 UC × 60 min = 10 UC-h
                    "2020-04-02 10:00",  # sobrecarga em 002: 5 × 120 min = 10 UC-h
                    "2020-03-05 10:00",  # circuito sem município: fora da conta
                    "2020-07-01 10:00",  # fora da quadra
                    "2020-03-03 10:00",  # programada
                    "2021-02-01 10:00",  # raios em 001: 1 UC-h
                ]
            ),
            "afetados": [10, 5, 10, 50, 50, 1],
            "duracao_min": [60.0, 120.0, 60.0, 60.0, 60.0, 60.0],
            "classe": ["nao_programada"] * 4 + ["programada", "nao_programada"],
            "causa_grupo": [
                "Meio ambiente",
                "Próprias do sistema",
                "Terceiros",
                "Meio ambiente",
                "Meio ambiente",
                "Meio ambiente",
            ],
            "causa_detalhe": [
                "Descarga atmosférica",
                "Sobrecarga",
                "Abalroamento",
                "Descarga atmosférica",
                "Descarga atmosférica",
                "Descarga atmosférica",
            ],
        }
    ).to_parquet(path)
    return path


MAPPING = pd.DataFrame({"alimentador": ["A1", "A2"], "municipio_ibge": ["001", "002"]})


def test_municipal_quadra_hours_classifies_maps_and_fills_zeros(tmp_path: Path) -> None:
    hours, coverage = municipal_quadra_hours(
        duckdb.connect(), [_trechos(tmp_path)], MAPPING, [2020, 2021]
    )
    assert len(hours) == 2 * 4 * 2 * len(MECHANISMS)
    assert hours["uc_horas"].sum() == pytest.approx(21.0)
    raios = hours[
        (hours["ano"] == 2020) & (hours["mes"] == 3) & (hours["mecanismo"] == "raios")
    ].set_index("municipio_ibge")["uc_horas"]
    assert raios.to_dict() == {"001": pytest.approx(10.0), "002": 0.0}
    equip = hours[(hours["mecanismo"] == "equipamento e sobrecarga") & (hours["uc_horas"] > 0)]
    assert equip[["ano", "mes", "municipio_ibge"]].to_dict(orient="records") == [
        {"ano": 2020, "mes": 4, "municipio_ibge": "002"}
    ]
    assert coverage == [
        {"ano": 2020, "uc_horas": pytest.approx(30.0), "frac_usada": pytest.approx(2 / 3)},
        {"ano": 2021, "uc_horas": pytest.approx(1.0), "frac_usada": pytest.approx(1.0)},
    ]


def test_municipal_quadra_hours_refuses_a_year_without_records(tmp_path: Path) -> None:
    with pytest.raises(DataSchemaError, match="2022"):
        municipal_quadra_hours(duckdb.connect(), [_trechos(tmp_path)], MAPPING, [2020, 2022])


def test_per_customer_divides_by_customers_and_adds_the_state() -> None:
    hours = pd.DataFrame(
        {
            "ano": [2020, 2020, 2020],
            "mes": [3, 3, 3],
            "municipio_ibge": ["001", "002", "003"],
            "mecanismo": ["raios"] * 3,
            "uc_horas": [10.0, 90.0, 99.0],
        }
    )
    uc = pd.Series({"001": 10.0, "002": 30.0})
    out = per_customer(hours, uc).set_index("municipio_ibge")["horas_por_uc"]
    assert out.to_dict() == {"001": 1.0, "002": 3.0, STATE: 2.5}  # 003 fora: sem UCs


def test_anomalies_use_the_same_reference_years() -> None:
    rain = pd.DataFrame(
        {"ano": [2020, 2021, 2022], "mes": [3, 3, 3], "chuva_mm": [50.0, 150.0, 1000.0]}
    )
    temp = pd.DataFrame(
        {"ano": [2020, 2021, 2022], "mes": [3, 3, 3], "temp_max": [30.0, 32.0, 40.0]}
    )
    climate = climate_anomalies(rain, temp, [2020, 2021])
    assert climate["x_chuva"].tolist() == pytest.approx([-0.5, 0.5, 9.0])
    assert climate["x_temperatura"].tolist() == pytest.approx([-1.0, 1.0, 9.0])
    state = pd.DataFrame(
        {
            "ano": [2020, 2021, 2022, 2020, 2021, 2020],
            "mes": [3] * 6,
            "mecanismo": ["raios"] * 3 + ["equipamento e sobrecarga"] * 2 + ["outras"],
            "horas_por_uc": [1.0, 3.0, 100.0, 2.0, 2.0, 5.0],
        }
    )
    out = monthly_anomalies(state, climate, [2020, 2021])
    assert out.to_dict(orient="records") == [
        {"ano": 2020, "mes": 3, "mecanismo": "equipamento e sobrecarga", "r": 0.0, "x": -1.0},
        {"ano": 2021, "mes": 3, "mecanismo": "equipamento e sobrecarga", "r": 0.0, "x": 1.0},
        {"ano": 2020, "mes": 3, "mecanismo": "raios", "r": -0.5, "x": -0.5},
        {"ano": 2021, "mes": 3, "mecanismo": "raios", "r": 0.5, "x": 0.5},
    ]


def test_fit_beta_through_the_origin() -> None:
    x = np.array([-0.5, 0.2, 0.4, np.nan])
    assert fit_beta(0.8 * x, x) == pytest.approx(0.8)
    with pytest.raises(DataSchemaError):
        fit_beta(np.array([0.1, 0.2]), np.array([0.0, 0.0]))


def _exact_anomalies() -> pd.DataFrame:
    rows = []
    slopes = {"raios": 0.5, "vento e árvores": 0.5, "equipamento e sobrecarga": 0.1}
    for ano in (2019, 2020, 2021, 2022):
        for mes in (2, 3, 4, 5):
            x = (ano - 2020.5) / 10 + (mes - 3.5) / 20
            for mech, beta in slopes.items():
                rows.append({"ano": ano, "mes": mes, "mecanismo": mech, "r": beta * x, "x": x})
    return pd.DataFrame(rows)


def test_fit_sensitivities_bootstraps_whole_years_reproducibly() -> None:
    a = _exact_anomalies()
    sens = fit_sensitivities(a, draws=200, seed=42)
    assert list(sens) == ["raios", "vento e árvores", "equipamento e sobrecarga"]
    raios = sens["raios"].summary()
    assert raios["beta"] == pytest.approx(0.5)
    assert raios["p10"] == pytest.approx(0.5) and raios["p90"] == pytest.approx(0.5)
    assert raios["meses"] == 16 and raios["variavel"] == "chuva"
    assert raios["x_min"] == pytest.approx(a["x"].min())
    assert sens["equipamento e sobrecarga"].variavel == "temperatura"
    again = fit_sensitivities(a, draws=200, seed=42)
    assert np.array_equal(sens["raios"].draws, again["raios"].draws, equal_nan=True)


def test_baseline_and_history_average_whole_quadras() -> None:
    rows = []
    for ano, raios in ((2020, 1.0), (2021, 3.0)):
        for mes in (2, 3):
            for mech, value in (("raios", raios), ("outras", 1.0)):
                rows.append(
                    {
                        "ano": ano,
                        "mes": mes,
                        "municipio_ibge": "001",
                        "mecanismo": mech,
                        "horas_por_uc": value,
                    }
                )
    hours_uc = pd.DataFrame(rows)
    base = baseline(hours_uc, [2020, 2021]).set_index("mecanismo")["horas_por_uc"]
    assert base.to_dict() == {"outras": 2.0, "raios": 4.0}  # quadras: 2+2 e 2+6
    h = history(hours_uc, [2020, 2021]).iloc[0]
    assert (h["media"], h["minimo"], h["maximo"]) == (6.0, 4.0, 8.0)


def _sens(beta: float, draws: list[float], variable: str, mech: str) -> Sensitivity:
    return Sensitivity(mech, variable, beta, np.array(draws), -0.5, 0.5, 16)


SENS = {
    "raios": _sens(0.5, [0.4, 0.5, 0.6], "chuva", "raios"),
    "vento e árvores": _sens(0.0, [0.0, 0.0, 0.0], "chuva", "vento e árvores"),
    "equipamento e sobrecarga": _sens(
        0.1, [0.1, 0.1, 0.1], "temperatura", "equipamento e sobrecarga"
    ),
}
BASE = pd.DataFrame(
    {
        "municipio_ibge": ["001"] * 4,
        "mecanismo": ["raios", "vento e árvores", "equipamento e sobrecarga", "outras"],
        "horas_por_uc": [2.0, 1.0, 3.0, 4.0],
    }
)


def test_scenario_hours_applies_each_mechanism_with_its_uncertainty() -> None:
    out = scenario_hours(BASE, SENS, {"chuva": -0.4, "temperatura": 1.0}).iloc[0]
    # raios 2·(1 − 0,2) + vento 1 + equipamento 3·1,1 + outras 4
    assert out["central"] == pytest.approx(9.9)
    # reamostragens: raios 1,68 / 1,60 / 1,52 → totais 9,98 / 9,90 / 9,82
    assert out["p10"] == pytest.approx(9.836) and out["p90"] == pytest.approx(9.964)
    assert extrapolation(SENS, {"chuva": -0.4, "temperatura": 1.0}) == ["equipamento e sobrecarga"]


def test_scenario_hours_clip_at_zero_and_flag_extrapolation() -> None:
    climate = {"chuva": -3.0, "temperatura": 0.0}
    out = scenario_hours(BASE, SENS, climate).iloc[0]
    assert out["central"] == pytest.approx(0.0 + 1.0 + 3.0 + 4.0)
    assert extrapolation(SENS, climate) == ["raios", "vento e árvores"]
    changes = mechanism_changes(SENS, climate)
    assert changes["raios"]["variacao"] == -1.0 and changes["vento e árvores"]["variacao"] == 0.0


def test_climate_scenarios_use_el_nino_quadras_and_el_nino_heat() -> None:
    rain_quadra = pd.DataFrame(
        {"ano": [2001, 2002, 2003, 2019, 2020], "chuva_mm": [50.0, 80.0, 110.0, 100.0, 100.0]}
    )
    roni = pd.DataFrame(
        [
            {
                "ano": a,
                "mes": m,
                "estacao": "X",
                "roni": 1.0 if a < 2010 else (0.8 if (a == 2019 and m <= 3) else 0.0),
            }
            for a in (2001, 2002, 2003, 2019, 2020)
            for m in range(1, 13)
        ]
    )
    heat = {1: 0.5, 2: 0.7, 3: 0.9}
    climate = pd.DataFrame(
        [
            {
                "ano": a,
                "mes": m,
                "x_chuva": 0.0,
                "x_temperatura": heat.get(m, 0.0) if a == 2019 else -0.3,
            }
            for a in (2019, 2020)
            for m in range(1, 13)
        ]
    )
    scenarios, info = climate_scenarios(rain_quadra, roni, climate, [2019, 2020])
    assert scenarios["tipico"] == {"chuva": pytest.approx(-0.2), "temperatura": pytest.approx(0.7)}
    assert scenarios["seco"]["chuva"] == pytest.approx(-0.5)
    assert scenarios["chuvoso"]["chuva"] == pytest.approx(0.1)
    assert scenarios["referencia"] == {"chuva": 0.0, "temperatura": 0.0}
    assert [q["ano"] for q in info["quadras_el_nino"]] == [2001, 2002, 2003]
    assert info["meses_el_nino_temperatura"] == 3
    assert info["chuva_quadra_referencia_mm"] == pytest.approx(100.0)
    assert info["faixa_chuva_quadras_referencia"] == [0.0, 0.0]


def test_leave_one_out_keeps_climate_when_it_explains_the_quadras(
    outlook_world: Callable[[bool], dict[str, Any]],
) -> None:
    w = outlook_world(True)
    hours_uc = per_customer(w["hours"], w["uc"])
    v = leave_one_out(
        hours_uc, w["rain_monthly"], w["rain_quadra"], w["temp_monthly"], w["uc"], w["years"]
    )
    assert [r["ano"] for r in v["por_ano"]] == w["years"]
    # horas lineares na chuva: com o clima observado, a previsão de cada quadra é exata
    assert all(r["erro_estado_clima"] < 1e-9 for r in v["por_ano"])
    assert v["somas"]["erro_estado_base"] > 0.1 and v["somas"]["erro_municipios_base"] > 0.1
    assert v["usar_clima"] is True


def test_leave_one_out_drops_climate_without_signal(
    outlook_world: Callable[[bool], dict[str, Any]],
) -> None:
    w = outlook_world(False)
    hours_uc = per_customer(w["hours"], w["uc"])
    v = leave_one_out(
        hours_uc, w["rain_monthly"], w["rain_quadra"], w["temp_monthly"], w["uc"], w["years"]
    )
    assert v["usar_clima"] is False  # empate (ruído de arredondamento) não conta como ganho


def test_build_outlook_assembles_scenarios_for_state_and_municipalities(
    outlook_world: Callable[[bool], dict[str, Any]],
) -> None:
    w = outlook_world(True)
    r = build_outlook(
        w["hours"],
        w["coverage"],
        w["uc"],
        w["rain_monthly"],
        w["rain_quadra"],
        w["temp_monthly"],
        w["roni"],
        w["years"],
        target_year=2027,
        draws=50,
    )
    json.dumps(r, allow_nan=False)  # JSON estrito: sem NaN nem tipos do NumPy
    assert r["definicoes"]["anos_referencia"] == [2019, 2022]
    assert [c["id"] for c in r["cenarios"]] == ["tipico", "seco", "chuvoso", "referencia"]
    est = r["estado"]
    # quadra por consumidor: raios 2, vento 0,8, equipamento 1,2, outras 4 = 8
    assert est["historico"] == {
        "media": pytest.approx(8.0),
        "minimo": pytest.approx(7.36),
        "maximo": pytest.approx(8.64),
    }
    assert est["cenarios"]["referencia"]["central"] == pytest.approx(8.0)
    assert est["cenarios"]["tipico"]["central"] == pytest.approx(7.68)  # raios 2·(1 − 0,16)
    assert est["faixa_el_nino"] == [pytest.approx(7.2), pytest.approx(8.16)]
    seco = next(c for c in r["cenarios"] if c["id"] == "seco")
    assert seco["extrapolacao"] == ["raios", "vento e árvores"]  # −50% fora de [−40%, +40%]
    assert sorted(r["municipios"]) == ["001", "002"]
    assert r["validacao"]["usar_clima"] is True
