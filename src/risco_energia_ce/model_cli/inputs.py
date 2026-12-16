"""Entradas do modelo de um estado lidas dos relatórios e dos painéis (desenho §6)."""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from risco_energia_ce.config import PANEL_WINDOW
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.modeling.region_windows import published_circuits
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.validation.month_gaps import gap_summary, monthly_counts, read_period


def _read(path: Path, hint: str) -> dict[str, Any]:
    if not path.exists():
        raise MissingInputError(f"{path.name} ausente: rode `{hint}`.")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def as_months(summary: Mapping[str, Mapping[str, Any]]) -> dict[str, tuple[date, ...]]:
    """Meses sem dado por distribuidora, a partir do resumo de `gap_summary`."""
    return {
        slug: tuple(date.fromisoformat(m) for m in item["meses_sem_dado"])
        for slug, item in summary.items()
    }


def measure_missing(paths: RegionPaths) -> dict[str, dict[str, Any]]:
    """Mede de novo, nos trechos, os meses sem dado de cada distribuidora."""
    trechos = {d.slug: paths.distributor(d.slug).trechos for d in paths.region.distributors}
    absent = [p.name for p in trechos.values() if not p.exists()]
    if absent:
        raise MissingInputError(f"Faltam trechos {absent}: rode `risco audit interruptions`.")
    start, end = read_period(*(date.fromisoformat(d) for d in PANEL_WINDOW))
    con = connect()
    return {slug: gap_summary(monthly_counts(con, p, start, end)) for slug, p in trechos.items()}


def load_missing(paths: RegionPaths) -> dict[str, tuple[date, ...]]:
    data = _read(paths.report("meses_sem_dado"), f"risco model gaps --state {paths.region.code}")
    return as_months(data["por_distribuidora"])


def load_published(paths: RegionPaths) -> dict[str, set[str]]:
    code = paths.region.code
    data = _read(
        paths.report("localizaveis_municipio"),
        f"risco audit municipal-localizable --state {code}",
    )
    if not paths.circuits_municipality.exists():
        raise MissingInputError(
            f"{paths.circuits_municipality.name} ausente: rode "
            f"`risco audit municipalities --state {code}`."
        )
    passing = {m["municipio_ibge"] for m in data["municipios"] if m["passa"]}
    return published_circuits(pd.read_parquet(paths.circuits_municipality), passing)


def load_last_published(paths: RegionPaths) -> dict[str, int | None]:
    """Último mês com volume no arquivo de 2026 de cada distribuidora (D-047)."""
    out: dict[str, int | None] = {}
    for d in paths.region.distributors:
        report = paths.distributor(d.slug).report("interrupcoes")
        data = _read(report, f"risco audit interruptions --state {paths.region.code}")
        out[d.slug] = data["publicacao"]["ultimo_mes_com_volume"]
    return out


def panel_paths(paths: RegionPaths) -> dict[str, Path]:
    out = {d.slug: paths.distributor(d.slug).panel for d in paths.region.distributors}
    absent = [p.name for p in out.values() if not p.exists()]
    if absent:
        raise MissingInputError(
            f"Faltam painéis {absent}: rode `risco model panel --state {paths.region.code}`."
        )
    return out
