"""Publicação de um estado com várias distribuidoras (D-054 §5.4 a §5.6).

- Universo: as cidades que passam no teste da D-049 e o município dominante de cada
  circuito, dos relatórios da pesquisa refeitos com a R5 (D-055). A rotina atualiza os
  números, não o universo. A página do estado agrega só esses circuitos (D-051).
- Ficha: período comum (`region_period.sheet_months`), sem anualizar; perfil dos meses com
  os meses sem dado de cada distribuidora corrigidos (`month_profile`).
- Chances: J1D ao vivo (`region_forecast`); teste final = universo publicado do holdout
  travado (`reports/sp_f1_holdout.json`, D-053).
- Quadra chuvosa: não existe fora do Ceará; a fração fica nula.
- Página de cada distribuidora (esquema 3, D-056): agregados e qualidade gravados pela
  remontagem em `atual/`, mais a rede, os meses sem dado e o holdout por distribuidora.
"""

import json
import logging
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from risco_energia_ce.config import SITE_MIN_UC, SITE_PROFILE_FIRST_YEAR
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.modeling.protocol import HOLDOUT_MONTHS
from risco_energia_ce.product.circuit_keys import qualify, split_circuit_rows
from risco_energia_ce.product.distributor_model import distributor_validations, model_block
from risco_energia_ce.product.distributor_page import PageInputs, distributor_page, with_pages
from risco_energia_ce.product.distributors import HORIZONS, distributor_catalog
from risco_energia_ce.product.fit_key import fit_key
from risco_energia_ce.product.fit_store import cached_forecast
from risco_energia_ce.product.forecast import next_windows
from risco_energia_ce.product.month_profile import reweight_missing_months
from risco_energia_ce.product.region_forecast import (
    LABEL,
    MODEL,
    region_fit_live,
    region_predict_live,
)
from risco_energia_ce.product.region_period import sheet_meta, sheet_months
from risco_energia_ce.product.region_product import (
    RegionProductPaths,
    load_distributor_quality,
    load_product_version,
)
from risco_energia_ce.product.reliability import circuit_sheet, municipality_sheet, profile_period
from risco_energia_ce.product.site import final_test_from_results, forecast_meta
from risco_energia_ce.product.site_data import build_site_data, customer_hours
from risco_energia_ce.product.without_sheet import ibge_names, without_sheet
from risco_energia_ce.profiling.columns import parquet_relation
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import Region

logger = logging.getLogger(__name__)

RAINY_SHARE = "frac_quadra_chuvosa"


@dataclass(frozen=True)
class RegionSiteInputs:
    """O que a publicação de um estado com várias distribuidoras lê."""

    region: Region
    product: RegionProductPaths
    research: RegionPaths
    holdout: Path
    frozen_missing: Mapping[str, tuple[date, ...]]  # meses sem dado travados (D-051, D-052)
    sheet_floor: date | None  # 1º mês que a ficha pode mostrar (SP: jan/2026)
    fits: Path | None = None  # ajuste guardado do modelo (D-054 §5.8); sem ela, treina sempre


def merge_missing(*sources: Mapping[str, Sequence[date]]) -> dict[str, tuple[date, ...]]:
    """União dos meses sem dado de cada distribuidora, em ordem."""
    out: dict[str, set[date]] = {}
    for source in sources:
        for slug, months in source.items():
            out.setdefault(slug, set()).update(months)
    return {slug: tuple(sorted(months)) for slug, months in sorted(out.items())}


def published_mapping(circuits_municipality: pd.DataFrame, passing: Set[str]) -> pd.DataFrame:
    """Circuitos do universo publicado, com a chave `distribuidora|código`."""
    m = circuits_municipality[circuits_municipality["municipio_ibge"].astype(str).isin(passing)]
    keys = [qualify(s, c) for s, c in zip(m["distribuidora"], m["alimentador"], strict=True)]
    out = pd.DataFrame(
        {
            "alimentador": keys,
            "distribuidora": m["distribuidora"].to_numpy(),
            "municipio_ibge": m["municipio_ibge"].astype(str).to_numpy(),
        }
    )
    return out.sort_values("alimentador", ignore_index=True)


def municipality_distributors(circuits: pd.DataFrame) -> dict[str, list[str]]:
    """Distribuidoras de cada cidade, da que atende mais consumidores para a que atende menos."""
    g = (
        circuits.groupby(["municipio_ibge", "distribuidora"], as_index=False)["uc_total"]
        .sum()
        .sort_values(["municipio_ibge", "uc_total", "distribuidora"], ascending=[True, False, True])
    )
    return {str(code): list(rows["distribuidora"]) for code, rows in g.groupby("municipio_ibge")}


def finish_region_data(
    data: Mapping[str, Any],
    region: Region,
    holdout: Mapping[str, Any] | None,
    distributors_by_city: Mapping[str, list[str]],
    names: Mapping[str, str],
    localizable: pd.DataFrame,
) -> dict[str, Any]:
    """Campos do esquema 2 sobre o que `build_site_data` monta."""
    out = dict(data)
    out["uf"] = {"sigla": region.code.upper(), "nome": region.name}
    out["distribuidoras"] = distributor_catalog(region, holdout)
    out["estado"] = {**data["estado"], RAINY_SHARE: None}
    out["municipios"] = [
        {
            **m,
            RAINY_SHARE: None,
            "distribuidoras": list(distributors_by_city.get(str(m["codigo"]), [])),
            "lista_circuitos": split_circuit_rows(m["lista_circuitos"]),
        }
        for m in data["municipios"]
    ]
    out["sem_ficha"] = without_sheet(names, {m["codigo"] for m in data["municipios"]}, localizable)
    return out


def _page_files(prod: RegionProductPaths, region: Region) -> list[Path]:
    current = prod.current
    return [
        path
        for d in region.distributors
        for path in (
            prod.distributor_hours(current, d.slug),
            prod.distributor_durations(current, d.slug),
            prod.distributor_quality(current, d.slug),
            prod.circuits_geo(current, d.slug),
        )
    ]


def region_pages(
    con: duckdb.DuckDBPyConnection,
    data: Mapping[str, Any],
    inputs: RegionSiteInputs,
    circuits: pd.DataFrame,
    missing: Mapping[str, Sequence[date]],
    holdout: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Página de cada distribuidora, com os arquivos de `atual/` que a remontagem gravou.

    `circuits` são os circuitos da ficha já com a coluna `distribuidora`.
    """
    prod = inputs.product
    current = prod.current
    pages: dict[str, dict[str, Any]] = {}
    for d in inputs.region.distributors:
        network = pd.read_parquet(prod.circuits_geo(current, d.slug), columns=["CTMT", "uc_total"])
        page_inputs = PageInputs(
            slug=d.slug,
            hours=parquet_relation(prod.distributor_hours(current, d.slug)),
            durations=parquet_relation(prod.distributor_durations(current, d.slug)),
            network=network,
            quality=load_distributor_quality(prod, d.slug),
            missing=tuple(missing.get(d.slug, ())),
            model=model_block(holdout, distributor_validations(holdout, d.slug)),
        )
        pages[d.slug] = distributor_page(con, page_inputs, data, circuits, SITE_MIN_UC)
    return pages


def _require(paths: Sequence[Path]) -> None:
    absent = [str(p) for p in paths if not p.exists()]
    if absent:
        raise MissingInputError(f"Entradas da publicação ausentes: {', '.join(absent)}")


def region_forecasts(
    panels: Mapping[str, Path],
    starts: Mapping[str, date],
    data_until: date,
    missing: Mapping[str, Sequence[date]],
    fits: Path | None,
) -> dict[str, pd.DataFrame]:
    """Chance de cada horizonte, com o ajuste guardado em `fits` quando ele serve.

    A chave segue os painéis, "dados até" e os meses sem dado: um mês novo sem dado, ou uma
    distribuidora nova, treina de novo.
    """
    params = {
        "rotulo": LABEL,
        "modelo": MODEL,
        "dados_ate": data_until,
        "meses_sem_dado": {s: list(ms) for s, ms in sorted(missing.items())},
    }
    out = {}
    for horizon in HORIZONS:
        key = fit_key("sp", horizon, panels, params)
        train = partial(region_fit_live, panels, horizon, data_until, missing)
        predict = partial(
            region_predict_live,
            panels=panels,
            horizon=horizon,
            start=starts[horizon],
            data_until=data_until,
            missing=missing,
        )
        f = cached_forecast(fits / horizon if fits else None, key, train, predict)
        keys = [qualify(s, c) for s, c in zip(f["distribuidora"], f["alimentador"], strict=True)]
        out[horizon] = pd.DataFrame(
            {"alimentador": keys, "probabilidade": f["probabilidade"].to_numpy()}
        )
    return out


@dataclass(frozen=True)
class RegionContent:
    """O que a publicação de um estado mostra e as chances de onde ela saiu."""

    data: dict[str, Any]  # os `dados` do esquema 3
    forecasts: Mapping[str, pd.DataFrame] = field(compare=False, repr=False)


def assemble_region_site(
    con: duckdb.DuckDBPyConnection, inputs: RegionSiteInputs, today: date
) -> RegionContent:
    """Monta a publicação de um estado com várias distribuidoras, sem escrever nada."""
    region, prod, research = inputs.region, inputs.product, inputs.research
    current = prod.current
    panels = {d.slug: prod.panel(current, d.slug) for d in region.distributors}
    sheet_trechos, sheet_circuits = prod.sheet_trechos(current), prod.sheet_circuits(current)
    localizable_report = research.report("localizaveis_municipio")
    _require(
        [
            *panels.values(),
            sheet_trechos,
            sheet_circuits,
            inputs.holdout,
            research.circuits_municipality,
            localizable_report,
            research.municipalities,
            *_page_files(prod, region),
        ]
    )
    version = load_product_version(prod)
    data_until = version.data_until
    missing = merge_missing(inputs.frozen_missing, version.missing)
    for slug, months in sorted(version.missing.items()):
        new = sorted(set(months) - set(inputs.frozen_missing.get(slug, ())))
        if new:
            logger.warning("region_site.new_missing_months slug=%s months=%s", slug, new)

    starts = next_windows(today)
    forecasts = region_forecasts(panels, starts, data_until, missing, inputs.fits)

    sheet = sheet_months(data_until, missing, inputs.sheet_floor)
    localizable = pd.DataFrame(
        json.loads(localizable_report.read_text(encoding="utf-8"))["municipios"]
    )
    localizable["municipio_ibge"] = localizable["municipio_ibge"].astype(str)
    passing = set(localizable.loc[localizable["passa"].astype(bool), "municipio_ibge"])
    mapping = published_mapping(pd.read_parquet(research.circuits_municipality), passing)
    circuits = circuit_sheet(
        con,
        sheet_trechos,
        sheet_circuits,
        sheet.start,
        sheet.end,
        sheet.start,
        sheet.end,
        excluded_months=sheet.excluded,
    )
    circuits = circuits.drop(columns=["municipio_ibge"]).merge(
        mapping, on="alimentador", how="inner", validate="one_to_one"
    )
    municipalities = municipality_sheet(circuits)
    names = ibge_names(research.municipalities)
    profile = profile_period(sheet.end, SITE_PROFILE_FIRST_YEAR)
    p0, p1 = (d.isoformat() for d in profile)
    monthly = pd.concat(
        [
            reweight_missing_months(
                customer_hours(
                    con,
                    [sheet_trechos],
                    mapping[mapping["distribuidora"] == d.slug],
                    p0,
                    p1,
                    by="mes",
                ),
                profile,
                missing.get(d.slug, ()),
            )
            for d in region.distributors
        ],
        ignore_index=True,
    )
    causes = customer_hours(
        con,
        [sheet_trechos],
        mapping,
        sheet.start.isoformat(),
        sheet.end.isoformat(),
        by="causa",
        excluded_months=sheet.excluded,
    )
    holdout = json.loads(inputs.holdout.read_text(encoding="utf-8"))
    meta = {
        **forecast_meta(
            starts["semana"], starts["mes"], data_until, data_until + timedelta(days=1), today
        ),
        **sheet_meta(sheet, profile, data_until),
    }
    meta["previsao"]["teste_final"] = final_test_from_results(
        holdout["universos"]["publicado"]["resultados"],
        holdout["configuracao"]["modelos_produto"],
        HOLDOUT_MONTHS,
    )
    data = build_site_data(
        circuits, municipalities, names, forecasts, monthly, causes, meta, SITE_MIN_UC, None
    )
    logger.info(
        "region_site.assembled state=%s data_until=%s circuits=%d months=%d excluded=%s",
        region.code,
        data_until,
        len(circuits),
        len(sheet.months),
        [m.isoformat() for m in sheet.excluded],
    )
    finished = finish_region_data(
        data, region, holdout, municipality_distributors(circuits), names, localizable
    )
    pages = region_pages(con, finished, inputs, circuits, missing, holdout)
    return RegionContent(with_pages(finished, pages), forecasts)
