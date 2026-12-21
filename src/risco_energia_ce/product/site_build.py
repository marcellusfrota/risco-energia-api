"""Montagem do site a partir de um conjunto de entradas (as da pesquisa ou as do produto).

Saiu do `cli.py` para a rotina diária (D-036) poder gerar o site com os dados do produto,
sem tocar nos artefatos da pesquisa. `assemble_site` calcula os dados uma vez; deles saem o
site v1 (`write_site`) e o arquivo de publicação da API (D-038, `product/publication.py`).
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from risco_energia_ce.config import SITE_MIN_UC, SITE_PROFILE_FIRST_YEAR
from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.modeling.holdout import PRODUCT_MODELS
from risco_energia_ce.modeling.protocol import HOLDOUT_MONTHS, HOLDOUT_RELEASED
from risco_energia_ce.product.forecast import forecast_live, next_windows
from risco_energia_ce.product.reliability import (
    circuit_sheet,
    municipality_sheet,
    profile_period,
    sheet_period,
)
from risco_energia_ce.product.site import (
    final_test_meta,
    forecast_meta,
    period_meta,
    render_site,
)
from risco_energia_ce.product.site_data import build_site_data, customer_hours
from risco_energia_ce.product.vitrine import EMPTY_VITRINE, Vitrine, copy_photos, load_vitrine

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SiteInputs:
    panel: Path  # painel circuito-dia: histórico das chances
    trechos: Path  # 2025 em diante: ficha e município dominante
    trechos_history: Path  # 2018–2024: padrão dos meses
    circuits_geo: Path
    municipalities: Path  # nomes do IBGE
    holdout: Path  # resultado do teste final, para a nota da página
    outlook: Path  # perspectiva da quadra chuvosa; sem ela, sem a tela
    vitrine: Path | None = None  # vitrine.json da aba Produtos (D-037); sem ela, sem a aba

    def missing(self) -> list[Path]:
        required = (self.panel, self.trechos, self.circuits_geo, self.municipalities)
        return [p for p in required if not p.exists()]


@dataclass(frozen=True)
class SiteSummary:
    index: Path
    municipalities: int
    circuits: int
    chance_week: float
    chance_month: float
    sheet_label: str
    profile_label: str
    data_until: date
    products: int = 0
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class SiteContent:
    """Tudo o que o site e a publicação mostram, calculado uma vez."""

    data: dict[str, Any]  # saída de build_site_data, sem a vitrine
    vitrine: Vitrine
    data_until: date
    sheet_label: str
    profile_label: str
    # Circuitos da ficha (`site_circuits`), sem arredondar: a página da distribuidora (D-056).
    circuits: pd.DataFrame = field(compare=False, repr=False)


def site_circuits(
    con: duckdb.DuckDBPyConnection, trechos: Path, circuits_geo: Path, data_until: date
) -> tuple[pd.DataFrame, tuple[date, date]]:
    """Circuitos da ficha (12 meses mais recentes) com o município dominante de cada um."""
    sheet = sheet_period(data_until, HOLDOUT_RELEASED)
    return circuit_sheet(con, trechos, circuits_geo, *sheet, *sheet), sheet


def assemble_site(con: duckdb.DuckDBPyConnection, inputs: SiteInputs, today: date) -> SiteContent:
    """Calcula os dados do site, sem escrever nada. As chances valem para a próxima semana e
    o próximo mês a partir de `today`; o ajuste usa tudo o que já foi publicado (D-024)."""
    missing = inputs.missing()
    if missing:
        raise DataSchemaError(f"Entradas do site ausentes: {', '.join(str(p) for p in missing)}")
    starts = next_windows(today)
    panel = pd.read_parquet(inputs.panel)
    data_until = pd.to_datetime(panel["dia"]).max().date()
    train_until = data_until + timedelta(days=1) if HOLDOUT_RELEASED else min(HOLDOUT_MONTHS)
    forecasts = {
        h: forecast_live(
            panel,
            h,
            starts[h],
            data_until,
            train_until,
            allow_holdout=HOLDOUT_RELEASED,
            model=PRODUCT_MODELS[h],
        )
        for h in ("semana", "mes")
    }
    # Ficha nos 12 meses mais recentes (D-020). O município dominante sai do mesmo período
    # (só 2026 traz o código IBGE).
    circuits, sheet = site_circuits(con, inputs.trechos, inputs.circuits_geo, data_until)
    profile = profile_period(sheet[1], SITE_PROFILE_FIRST_YEAR)
    municipalities = municipality_sheet(circuits)
    names = {
        str(m["id"]): str(m["nome"])
        for m in json.loads(inputs.municipalities.read_text(encoding="utf-8"))
    }
    mapping = circuits.loc[circuits["municipio_ibge"].notna(), ["alimentador", "municipio_ibge"]]
    trechos = [p for p in (inputs.trechos_history, inputs.trechos) if p.exists()]
    p0, p1 = (d.isoformat() for d in profile)
    s0, s1 = (d.isoformat() for d in sheet)
    monthly = customer_hours(con, trechos, mapping, p0, p1, by="mes")
    causes = customer_hours(con, trechos, mapping, s0, s1, by="causa")
    meta = {
        **forecast_meta(starts["semana"], starts["mes"], data_until, train_until, today),
        **period_meta(sheet, profile, data_until),
    }
    if HOLDOUT_RELEASED and inputs.holdout.exists():
        holdout = json.loads(inputs.holdout.read_text(encoding="utf-8"))
        meta["previsao"]["teste_final"] = final_test_meta(holdout, PRODUCT_MODELS, HOLDOUT_MONTHS)
    outlook = (
        json.loads(inputs.outlook.read_text(encoding="utf-8")) if inputs.outlook.exists() else None
    )
    data = build_site_data(
        circuits, municipalities, names, forecasts, monthly, causes, meta, SITE_MIN_UC, outlook
    )
    vitrine = load_vitrine(inputs.vitrine) if inputs.vitrine else EMPTY_VITRINE
    logger.info("site.assembled data_until=%s today=%s", data_until, today)
    return SiteContent(
        data=data,
        vitrine=vitrine,
        data_until=data_until,
        sheet_label=str(meta["ficha"]["rotulo"]),
        profile_label=str(meta["perfil_meses"]["rotulo"]),
        circuits=circuits,
    )


def write_site(content: SiteContent, out_dir: Path) -> SiteSummary:
    """Escreve o site v1 em `out_dir`: página com os dados e a vitrine, e as fotos."""
    index = render_site({**content.data, "vitrine": content.vitrine.page_data()}, out_dir)
    copy_photos(content.vitrine, out_dir)
    est = content.data["estado"]
    logger.info("site.built out=%s", out_dir)
    return SiteSummary(
        index=index,
        municipalities=int(est["municipios"]),
        circuits=int(est["circuitos"]),
        chance_week=float(est["chance_semana"]),
        chance_month=float(est["chance_mes"]),
        sheet_label=content.sheet_label,
        profile_label=content.profile_label,
        data_until=content.data_until,
        products=len(content.vitrine.products),
        warnings=content.vitrine.warnings,
    )
