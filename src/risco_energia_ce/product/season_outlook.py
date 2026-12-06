"""Perspectiva da quadra chuvosa (D-031): cenários de horas sem energia por município.

Método fixado antes dos resultados, no desenho `2026-12-03-perspectiva-quadra-design.md`
(documentação do projeto, fora do repositório):

- Linha de base: horas por consumidor na quadra (fevereiro a maio), por município e mecanismo,
  na média das quadras de referência (2019–2026).
- Sensibilidade ao clima só em três mecanismos: raios e vento e árvores (chuva) e equipamento e
  sobrecarga (temperatura máxima). Modelo `r = β·x` pela origem, nos meses de quadra do estado:
  `r` = horas do mês ÷ média do mesmo mês − 1; `x` = chuva do mês ÷ média do mesmo mês − 1, ou
  temperatura máxima menos a média do mesmo mês (°C).
- Uma só referência (as quadras de referência) para `r`, `x` e a linha de base, de modo que
  `x = 0` devolve a própria linha de base. Correção de 2026-12-03, antes de qualquer cálculo:
  a versão anterior misturava a normal de chuva 1991–2020 com as horas de 2019–2025, e as
  quadras de 2019–2026 choveram acima da normal (spec §2.5).
- Incerteza: bootstrap de quadras inteiras (1.000 reamostragens, semente 42), de 10% a 90%.
- Cenários: as quadras de El Niño da série longa da FUNCEME (típico = mediana, mais seco, mais
  chuvoso); temperatura = anomalia média dos meses de El Niño nas quadras de referência.
- Validação: deixar uma quadra de fora; o clima só entra na tela se errar menos que a linha de
  base no total estadual e na média municipal ponderada por UCs, somados os anos.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd

from risco_energia_ce.config import QUADRA_CHUVOSA
from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.normalization.trechos import CLASS_UNPLANNED
from risco_energia_ce.profiling.columns import parquet_relation
from risco_energia_ce.validation.enso_context import enso_phase, season_roni
from risco_energia_ce.validation.enso_mechanisms import MECHANISM_SQL, MECHANISMS

logger = logging.getLogger(__name__)

STATE = "estado"
# Só os mecanismos com evidência nos nossos dados (D-029, D-030); a ordem é a dos relatórios.
CLIMATE_DRIVERS: dict[str, str] = {
    "raios": "chuva",
    "vento e árvores": "chuva",
    "equipamento e sobrecarga": "temperatura",
}
BOOTSTRAP_DRAWS = 1000
BOOTSTRAP_SEED = 42
LOW_Q, HIGH_Q = 0.10, 0.90
EL_NINO_SCENARIOS = ("tipico", "seco", "chuvoso")
TIE = 1e-9  # horas: diferença menor é ruído de arredondamento, não ganho


def municipal_quadra_hours(
    con: duckdb.DuckDBPyConnection,
    trechos: Sequence[Path],
    mapping: pd.DataFrame,
    years: Sequence[int],
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """UC-horas não programadas da quadra por ano, mês, município e mecanismo.

    `mapping`: `alimentador, municipio_ibge`, um município por circuito. Devolve a grade completa
    (zero onde não houve registro) e, por ano, as UC-horas da quadra e a fração delas que caiu em
    circuitos do `mapping` (o resto fica fora da conta).
    """
    months = ", ".join(str(m) for m in QUADRA_CHUVOSA)
    year_list = ", ".join(str(int(y)) for y in years)
    con.register("outlook_mapping", mapping[["alimentador", "municipio_ibge"]])
    try:
        df = con.execute(
            f"""
            WITH t AS (
                SELECT alimentador, year(inicio) AS ano, month(inicio) AS mes,
                       afetados * duracao_min / 60.0 AS uc_horas,
                       lower(strip_accents(coalesce(causa_grupo, ''))) AS g,
                       lower(strip_accents(coalesce(causa_detalhe, ''))) AS d
                FROM {parquet_relation(list(trechos))}
                WHERE classe = '{CLASS_UNPLANNED}'
                  AND month(inicio) IN ({months}) AND year(inicio) IN ({year_list})
            )
            SELECT t.ano, t.mes, m.municipio_ibge, {MECHANISM_SQL} AS mecanismo,
                   sum(t.uc_horas) AS uc_horas
            FROM t LEFT JOIN outlook_mapping m ON m.alimentador = t.alimentador
            GROUP BY ALL
            """
        ).df()
    finally:
        con.unregister("outlook_mapping")
    missing = sorted({int(y) for y in years} - {int(a) for a in df["ano"]})
    if missing:
        raise DataSchemaError(f"Quadras sem nenhum registro de interrupção: {missing}")
    total = df.groupby("ano")["uc_horas"].sum()
    kept = df[df["municipio_ibge"].notna()].copy()
    used = kept.groupby("ano")["uc_horas"].sum()
    coverage = [
        {
            "ano": int(a),
            "uc_horas": float(total[a]),
            "frac_usada": float(used.get(a, 0.0) / total[a]),
        }
        for a in sorted(total.index)
    ]
    kept["ano"] = kept["ano"].astype(int)
    kept["mes"] = kept["mes"].astype(int)
    kept["municipio_ibge"] = kept["municipio_ibge"].astype(str)
    grid = pd.MultiIndex.from_product(
        [
            sorted(int(y) for y in years),
            list(QUADRA_CHUVOSA),
            sorted(mapping["municipio_ibge"].astype(str).unique()),
            list(MECHANISMS),
        ],
        names=["ano", "mes", "municipio_ibge", "mecanismo"],
    ).to_frame(index=False)
    out = grid.merge(
        kept, on=["ano", "mes", "municipio_ibge", "mecanismo"], how="left", validate="one_to_one"
    )
    out["uc_horas"] = out["uc_horas"].fillna(0.0)
    if not np.isclose(out["uc_horas"].sum(), kept["uc_horas"].sum()):
        raise DataSchemaError("A grade da quadra perdeu UC-horas: confira o mapeamento.")
    logger.info(
        "outlook.hours years=%s rows=%d frac_usada=%s",
        list(years),
        len(out),
        [round(c["frac_usada"], 3) for c in coverage],
    )
    return out, coverage


def per_customer(hours: pd.DataFrame, uc: pd.Series) -> pd.DataFrame:
    """Acrescenta `horas_por_uc` (UC-horas ÷ UCs do município) e as linhas do estado.

    `uc`: UCs por município (índice = código IBGE). O estado (`STATE`) é o conjunto dos
    municípios de `uc`: soma das UC-horas ÷ soma das UCs.
    """
    h = hours[hours["municipio_ibge"].isin(uc.index)]
    state = (
        h.groupby(["ano", "mes", "mecanismo"], as_index=False)["uc_horas"]
        .sum()
        .assign(municipio_ibge=STATE)
    )
    out = pd.concat([h, state], ignore_index=True)
    denominators = pd.concat([uc.astype(float), pd.Series({STATE: float(uc.sum())})])
    out["horas_por_uc"] = out["uc_horas"] / out["municipio_ibge"].map(denominators)
    return out.sort_values(["municipio_ibge", "ano", "mes", "mecanismo"], ignore_index=True)


def climate_anomalies(
    rain_monthly: pd.DataFrame, temp_monthly: pd.DataFrame, years: Sequence[int]
) -> pd.DataFrame:
    """`ano, mes, x_chuva, x_temperatura` contra a média do mesmo mês nos `years`.

    `rain_monthly`: `ano, mes, chuva_mm`; `temp_monthly`: `ano, mes, temp_max`. Meses fora dos
    `years` também recebem anomalia (contra a mesma referência).
    """
    c = rain_monthly[["ano", "mes", "chuva_mm"]].merge(
        temp_monthly[["ano", "mes", "temp_max"]], on=["ano", "mes"], how="outer"
    )
    ref = c[c["ano"].isin(years)].groupby("mes")[["chuva_mm", "temp_max"]].mean()
    c["x_chuva"] = c["chuva_mm"] / c["mes"].map(ref["chuva_mm"]) - 1
    c["x_temperatura"] = c["temp_max"] - c["mes"].map(ref["temp_max"])
    return c[["ano", "mes", "x_chuva", "x_temperatura"]].sort_values(
        ["ano", "mes"], ignore_index=True
    )


def monthly_anomalies(
    state: pd.DataFrame, climate: pd.DataFrame, years: Sequence[int]
) -> pd.DataFrame:
    """`ano, mes, mecanismo, r, x` nos meses de quadra dos `years`, só mecanismos climáticos.

    `state`: `ano, mes, mecanismo, horas_por_uc` do estado; `climate`: de `climate_anomalies`
    com os mesmos `years`. `r` = horas ÷ média do mesmo mês e mecanismo nos `years` − 1.
    """
    s = state[state["ano"].isin(years) & state["mecanismo"].isin(list(CLIMATE_DRIVERS))].copy()
    s = s[s["mes"].isin(QUADRA_CHUVOSA)]
    reference = s.groupby(["mecanismo", "mes"])["horas_por_uc"].transform("mean")
    s["r"] = s["horas_por_uc"] / reference - 1
    s = s.merge(climate, on=["ano", "mes"], how="left", validate="many_to_one")
    rain = s["mecanismo"].map(CLIMATE_DRIVERS) == "chuva"
    s["x"] = np.where(rain, s["x_chuva"], s["x_temperatura"])
    s = s.replace([np.inf, -np.inf], np.nan)
    out = s[["ano", "mes", "mecanismo", "r", "x"]]
    return out.sort_values(["mecanismo", "ano", "mes"], ignore_index=True)


def fit_beta(r: npt.NDArray[np.float64], x: npt.NDArray[np.float64]) -> float:
    """Inclinação de `r = β·x` pela origem (mínimos quadrados): Σ r·x ÷ Σ x²."""
    ok = np.isfinite(r) & np.isfinite(x)
    den = float(np.sum(x[ok] ** 2))
    if den == 0.0:
        raise DataSchemaError("O clima não varia nos meses do ajuste: sem como medir β.")
    return float(np.sum(r[ok] * x[ok]) / den)


def _quantiles(values: npt.NDArray[np.float64]) -> tuple[float | None, float | None]:
    ok = values[np.isfinite(values)]
    if ok.size == 0:
        return None, None
    lo, hi = np.quantile(ok, [LOW_Q, HIGH_Q])
    return float(lo), float(hi)


@dataclass(frozen=True)
class Sensitivity:
    """β de um mecanismo e as reamostragens (na mesma ordem em todos os mecanismos)."""

    mecanismo: str
    variavel: str
    beta: float
    draws: npt.NDArray[np.float64]
    x_min: float
    x_max: float
    meses: int

    def summary(self) -> dict[str, Any]:
        lo, hi = _quantiles(self.draws)
        return {
            "mecanismo": self.mecanismo,
            "variavel": self.variavel,
            "beta": self.beta,
            "p10": lo,
            "p90": hi,
            "meses": self.meses,
            "x_min": self.x_min,
            "x_max": self.x_max,
        }


def fit_sensitivities(
    anomalies: pd.DataFrame, draws: int = BOOTSTRAP_DRAWS, seed: int = BOOTSTRAP_SEED
) -> dict[str, Sensitivity]:
    """β de cada mecanismo climático, com bootstrap de quadras inteiras.

    Cada reamostragem sorteia anos com reposição e vale para os três mecanismos ao mesmo tempo,
    para que a soma dos mecanismos num cenário saia de um mesmo mundo reamostrado.
    """
    years = np.array(sorted(int(a) for a in anomalies["ano"].unique()))
    rng = np.random.default_rng(seed)
    samples = rng.choice(years, size=(draws, len(years)), replace=True)
    out: dict[str, Sensitivity] = {}
    for mech, variable in CLIMATE_DRIVERS.items():
        a = anomalies[anomalies["mecanismo"] == mech].dropna(subset=["r", "x"])
        if a.empty:
            raise DataSchemaError(f"Sem meses para ajustar a sensibilidade de {mech}.")
        r_by = {int(y): g["r"].to_numpy(dtype=float) for y, g in a.groupby("ano")}
        x_by = {int(y): g["x"].to_numpy(dtype=float) for y, g in a.groupby("ano")}
        boot = np.full(draws, np.nan)
        for i, row in enumerate(samples):
            picked = [int(y) for y in row if int(y) in r_by]
            if not picked:
                continue
            r = np.concatenate([r_by[y] for y in picked])
            x = np.concatenate([x_by[y] for y in picked])
            den = float(np.sum(x**2))
            if den > 0:
                boot[i] = float(np.sum(r * x) / den)
        out[mech] = Sensitivity(
            mecanismo=mech,
            variavel=variable,
            beta=fit_beta(a["r"].to_numpy(dtype=float), a["x"].to_numpy(dtype=float)),
            draws=boot,
            x_min=float(a["x"].min()),
            x_max=float(a["x"].max()),
            meses=len(a),
        )
    return out


def baseline(hours_uc: pd.DataFrame, years: Sequence[int]) -> pd.DataFrame:
    """Média das quadras de `years`: `municipio_ibge, mecanismo, horas_por_uc`."""
    q = (
        hours_uc[hours_uc["ano"].isin(years)]
        .groupby(["municipio_ibge", "mecanismo", "ano"], as_index=False)["horas_por_uc"]
        .sum()
    )
    return q.groupby(["municipio_ibge", "mecanismo"], as_index=False)["horas_por_uc"].mean()


def history(hours_uc: pd.DataFrame, years: Sequence[int]) -> pd.DataFrame:
    """Total da quadra por município nos `years`: `municipio_ibge, media, minimo, maximo`."""
    q = (
        hours_uc[hours_uc["ano"].isin(years)]
        .groupby(["municipio_ibge", "ano"], as_index=False)["horas_por_uc"]
        .sum()
    )
    g = q.groupby("municipio_ibge")["horas_por_uc"].agg(media="mean", minimo="min", maximo="max")
    return g.reset_index()


def climate_scenarios(
    rain_quadra: pd.DataFrame,
    roni: pd.DataFrame,
    climate: pd.DataFrame,
    years: Sequence[int],
) -> tuple[dict[str, dict[str, float]], dict[str, Any]]:
    """Chuva (anomalia relativa) e temperatura (°C) de cada cenário, contra a referência.

    `rain_quadra`: `ano, chuva_mm` da quadra na série longa da FUNCEME; `roni`: `ano, mes, roni`;
    `climate`: de `climate_anomalies` com os mesmos `years`. Chuva dos cenários de El Niño:
    mediana, mínimo e máximo das quadras de El Niño da série longa. Temperatura: média da
    anomalia nos meses de El Niño dentro dos `years`.
    """
    ref = float(rain_quadra.loc[rain_quadra["ano"].isin(years), "chuva_mm"].mean())
    season = season_roni(roni)
    nino = season[season["fase"] == "El Niño"].merge(rain_quadra[["ano", "chuva_mm"]], on="ano")
    if nino.empty:
        raise DataSchemaError("Nenhuma quadra de El Niño com chuva medida na série longa.")
    nino = nino.assign(chuva=nino["chuva_mm"] / ref - 1).sort_values("ano", ignore_index=True)
    phase = roni.assign(fase=roni["roni"].map(enso_phase))
    hot = phase[(phase["fase"] == "El Niño") & phase["ano"].isin(years)][["ano", "mes"]]
    hot = hot.merge(climate, on=["ano", "mes"]).dropna(subset=["x_temperatura"])
    if hot.empty:
        raise DataSchemaError("Nenhum mês de El Niño com temperatura nos anos de referência.")
    temp = float(hot["x_temperatura"].mean())
    rain = nino["chuva"]
    scenarios = {
        "tipico": {"chuva": float(rain.median()), "temperatura": temp},
        "seco": {"chuva": float(rain.min()), "temperatura": temp},
        "chuvoso": {"chuva": float(rain.max()), "temperatura": temp},
        "referencia": {"chuva": 0.0, "temperatura": 0.0},
    }
    ref_rain = rain_quadra.loc[rain_quadra["ano"].isin(years), "chuva_mm"] / ref - 1
    info = {
        "quadras_el_nino": [
            {"ano": int(r.ano), "roni_quadra": float(r.roni_quadra), "chuva": float(r.chuva)}
            for r in nino.itertuples()
        ],
        "meses_el_nino_temperatura": len(hot),
        "chuva_quadra_referencia_mm": ref,
        "faixa_chuva_quadras_referencia": [float(ref_rain.min()), float(ref_rain.max())],
    }
    return scenarios, info


def scenario_hours(
    base: pd.DataFrame, sens: dict[str, Sensitivity], climate: dict[str, float]
) -> pd.DataFrame:
    """Horas por consumidor no cenário: `municipio_ibge, central, p10, p90`.

    `base`: de `baseline`. Cada mecanismo climático é multiplicado por max(0, 1 + β·x); os
    outros ficam na linha de base. A faixa de 10% a 90% sai das reamostragens de β (só a
    incerteza da sensibilidade, não a variação de um ano para o outro).
    """
    wide = base.pivot_table(
        index="municipio_ibge",
        columns="mecanismo",
        values="horas_por_uc",
        aggfunc="sum",
        fill_value=0.0,
    ).reindex(columns=list(MECHANISMS), fill_value=0.0)
    fixed = wide.drop(columns=list(CLIMATE_DRIVERS)).sum(axis=1).to_numpy(dtype=float)
    central = fixed.copy()
    n_draws = len(next(iter(sens.values())).draws)
    boot = np.repeat(fixed[:, None], n_draws, axis=1)
    for mech, s in sens.items():
        x = climate[s.variavel]
        b = wide[mech].to_numpy(dtype=float)
        central = central + b * max(0.0, 1.0 + s.beta * x)
        boot = boot + b[:, None] * np.clip(1.0 + s.draws * x, 0.0, None)[None, :]
    ok = np.isfinite(boot).all(axis=0) if n_draws else np.array([], dtype=bool)
    if ok.any():
        lo, hi = np.quantile(boot[:, ok], [LOW_Q, HIGH_Q], axis=1)
    else:
        lo = hi = np.full(len(wide), np.nan)
    return pd.DataFrame(
        {"municipio_ibge": wide.index.astype(str), "central": central, "p10": lo, "p90": hi}
    )


def extrapolation(sens: dict[str, Sensitivity], climate: dict[str, float]) -> list[str]:
    """Mecanismos em que o cenário sai da faixa de clima do ajuste ou zeraria as horas."""
    out = []
    for mech, s in sens.items():
        x = climate[s.variavel]
        if x < s.x_min or x > s.x_max or 1.0 + s.beta * x < 0.0:
            out.append(mech)
    return out


def mechanism_changes(
    sens: dict[str, Sensitivity], climate: dict[str, float]
) -> dict[str, dict[str, float | None]]:
    """Variação relativa de cada mecanismo climático no cenário (−1 = zera), com a faixa."""
    out: dict[str, dict[str, float | None]] = {}
    for mech, s in sens.items():
        x = climate[s.variavel]
        lo, hi = _quantiles(np.clip(s.draws * x, -1.0, None))
        out[mech] = {"variacao": max(-1.0, s.beta * x), "p10": lo, "p90": hi}
    return out


def leave_one_out(
    hours_uc: pd.DataFrame,
    rain_monthly: pd.DataFrame,
    rain_quadra: pd.DataFrame,
    temp_monthly: pd.DataFrame,
    uc: pd.Series,
    years: Sequence[int],
) -> dict[str, Any]:
    """Validação (spec §2.4): cada quadra prevista sem ela, (a) só a linha de base, (b) com clima.

    Erros em horas por consumidor: absoluto no estado e médio por município, ponderado pelas
    UCs. Em (b), o clima é o observado no ano deixado de fora, então mede o teto do método.
    Referências (linha de base, `r`, `x`) recalculadas sem o ano deixado de fora.
    """
    municipalities = [str(m) for m in uc.index]
    weights = uc.astype(float).reindex(municipalities)
    state = hours_uc[hours_uc["municipio_ibge"] == STATE]
    rows: list[dict[str, Any]] = []
    for year in years:
        train = [y for y in years if y != year]
        climate = climate_anomalies(rain_monthly, temp_monthly, train)
        sens = fit_sensitivities(monthly_anomalies(state, climate, train), draws=0)
        base = baseline(hours_uc, train)
        ref = float(rain_quadra.loc[rain_quadra["ano"].isin(train), "chuva_mm"].mean())
        rain_year = rain_quadra.loc[rain_quadra["ano"] == year, "chuva_mm"]
        temp_year = climate.loc[
            (climate["ano"] == year) & climate["mes"].isin(QUADRA_CHUVOSA), "x_temperatura"
        ].dropna()
        if rain_year.empty or temp_year.empty:
            raise DataSchemaError(f"Sem chuva ou temperatura da quadra de {year} para validar.")
        x = {"chuva": float(rain_year.iloc[0]) / ref - 1, "temperatura": float(temp_year.mean())}
        with_climate = scenario_hours(base, sens, x).set_index("municipio_ibge")["central"]
        flat = base.groupby("municipio_ibge")["horas_por_uc"].sum()
        observed = hours_uc[hours_uc["ano"] == year].groupby("municipio_ibge")["horas_por_uc"].sum()

        def municipal_error(pred: pd.Series, observed: pd.Series = observed) -> float:
            gap = (pred.reindex(municipalities) - observed.reindex(municipalities)).abs()
            return float((gap * weights).sum() / weights.sum())

        rows.append(
            {
                "ano": int(year),
                "chuva": x["chuva"],
                "temperatura": x["temperatura"],
                "observado_estado": float(observed[STATE]),
                "base_estado": float(flat[STATE]),
                "clima_estado": float(with_climate[STATE]),
                "erro_estado_base": abs(float(flat[STATE] - observed[STATE])),
                "erro_estado_clima": abs(float(with_climate[STATE] - observed[STATE])),
                "erro_municipios_base": municipal_error(flat),
                "erro_municipios_clima": municipal_error(with_climate),
            }
        )
    keys = (
        "erro_estado_base",
        "erro_estado_clima",
        "erro_municipios_base",
        "erro_municipios_clima",
    )
    sums = {k: float(sum(r[k] for r in rows)) for k in keys}
    use = (
        sums["erro_estado_clima"] < sums["erro_estado_base"] - TIE
        and sums["erro_municipios_clima"] < sums["erro_municipios_base"] - TIE
    )
    logger.info("outlook.validation sums=%s usar_clima=%s", sums, use)
    return {"por_ano": rows, "somas": sums, "usar_clima": bool(use)}


def build_outlook(
    hours: pd.DataFrame,
    coverage: list[dict[str, Any]],
    uc: pd.Series,
    rain_monthly: pd.DataFrame,
    rain_quadra: pd.DataFrame,
    temp_monthly: pd.DataFrame,
    roni: pd.DataFrame,
    years: Sequence[int],
    target_year: int,
    draws: int = BOOTSTRAP_DRAWS,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Linha de base, sensibilidades, cenários e validação num dicionário pronto para JSON."""
    ref_years = [int(y) for y in years]
    hours_uc = per_customer(hours, uc)
    climate = climate_anomalies(rain_monthly, temp_monthly, ref_years)
    state = hours_uc[hours_uc["municipio_ibge"] == STATE]
    sens = fit_sensitivities(monthly_anomalies(state, climate, ref_years), draws, seed)
    scenarios, info = climate_scenarios(rain_quadra, roni, climate, ref_years)
    base = baseline(hours_uc, ref_years)
    hist = history(hours_uc, ref_years).set_index("municipio_ibge")
    tables = {
        k: scenario_hours(base, sens, v).set_index("municipio_ibge") for k, v in scenarios.items()
    }
    validation = leave_one_out(hours_uc, rain_monthly, rain_quadra, temp_monthly, uc, ref_years)

    def entry(code: str) -> dict[str, Any]:
        h = hist.loc[code]
        by = {
            k: {
                "central": float(t.at[code, "central"]),
                "p10": float(t.at[code, "p10"]),
                "p90": float(t.at[code, "p90"]),
            }
            for k, t in tables.items()
        }
        nino = [by[k] for k in EL_NINO_SCENARIOS]
        return {
            "historico": {
                "media": float(h["media"]),
                "minimo": float(h["minimo"]),
                "maximo": float(h["maximo"]),
            },
            "cenarios": by,
            "faixa_el_nino": [min(c["p10"] for c in nino), max(c["p90"] for c in nino)],
        }

    names = {
        "tipico": "El Niño típico",
        "seco": "El Niño mais seco",
        "chuvoso": "El Niño mais chuvoso",
        "referencia": f"Média de {ref_years[0]} a {ref_years[-1]}",
    }
    result: dict[str, Any] = {
        "definicoes": {
            "ano_alvo": int(target_year),
            "anos_referencia": [ref_years[0], ref_years[-1]],
            "meses_quadra": list(QUADRA_CHUVOSA),
            "mecanismos_climaticos": dict(CLIMATE_DRIVERS),
            "reamostragens": int(draws),
            "semente": int(seed),
            "quantis": [LOW_Q, HIGH_Q],
            "municipios": len(uc),
            "uc_total": float(uc.sum()),
        },
        "cobertura": coverage,
        "sensibilidades": [s.summary() for s in sens.values()],
        **info,
        "cenarios": [
            {
                "id": k,
                "nome": names[k],
                **v,
                "extrapolacao": extrapolation(sens, v),
                "mecanismos": mechanism_changes(sens, v),
            }
            for k, v in scenarios.items()
        ],
        "validacao": validation,
        "estado": entry(STATE),
        "municipios": {code: entry(code) for code in sorted(str(c) for c in uc.index)},
    }
    logger.info(
        "outlook.build municipalities=%d tipico_estado=%.2f usar_clima=%s",
        len(uc),
        result["estado"]["cenarios"]["tipico"]["central"],
        validation["usar_clima"],
    )
    return result
