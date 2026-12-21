"""Regressão do Ceará (D-045, desenho §4.3): artefatos regenerados contra a cópia de referência.

Tabelas são comparadas pelo conteúdo, não pelos bytes: a mesma tabela pode sair com
metadados diferentes. Colunas de ponto flutuante aceitam desvio relativo de até `RTOL`,
que só pode vir da ordem das somas em paralelo; esse caso sai como "igual na tolerância",
com o maior desvio, nunca como "igual".
"""

import json
import math
import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

from risco_energia_ce.errors import RegressionError
from risco_energia_ce.ingestion.download import sha256_file

RTOL = 1e-9
EQUAL = "igual"
EQUAL_WITHIN_TOLERANCE = "igual_na_tolerancia"
DIFFERENT = "diferente"
MISSING = "ausente"

# Caminhos relativos a api/. Cobrem extração, eventos, junção, histórico, geografia,
# prevalência, painel e ficha: tudo o que lê as constantes da Enel CE.
ARTIFACTS: tuple[str, ...] = (
    *(f"data/interim/interrupcoes_enel_ce_{year}.parquet" for year in range(2018, 2027)),
    "data/interim/trechos_enel_ce.parquet",
    "data/interim/trechos_enel_ce_historico.parquet",
    "data/interim/eventos_alimentador_enel_ce.parquet",
    "data/interim/eventos_enel_ce.parquet",
    "data/interim/bdgd_ctmt_enel_ce_2025-12-31.parquet",
    "data/processed/join_audit.parquet",
    "data/processed/circuitos_geo.parquet",
    "data/processed/circuitos_envoltorias.gpkg",
    "data/processed/painel_circuito_dia.parquet",
    "data/processed/ficha_circuitos_2025.parquet",
    "data/processed/ficha_municipios_2025.parquet",
    "reports/f0_2_extract_counts.json",
    "reports/f0_3_contagens.json",
    "reports/join_metrics.json",
    "reports/f0_5_geografia.json",
    "reports/f0_6_prevalencia.json",
    "reports/f1_historico.json",
    "reports/f1_painel.json",
    "reports/produto_ficha_2025.json",
)


@dataclass(frozen=True)
class ArtifactDiff:
    path: str
    status: str
    detail: str = ""


def copy_reference(
    project_root: Path, reference_root: Path, artifacts: Sequence[str] = ARTIFACTS
) -> list[dict[str, Any]]:
    """Copia os artefatos para `reference_root`, com o mesmo caminho relativo.

    Recusa sobrescrever uma referência existente: ela é tirada uma vez, antes da refatoração.
    """
    if reference_root.exists() and any(reference_root.iterdir()):
        raise RegressionError(
            f"{reference_root} já existe e não está vazia; a referência não é sobrescrita."
        )
    missing = [a for a in artifacts if not (project_root / a).exists()]
    if missing:
        raise RegressionError(f"Artefatos ausentes: {', '.join(missing)}")
    listing: list[dict[str, Any]] = []
    for relative in artifacts:
        dest = reference_root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project_root / relative, dest)
        listing.append(
            {"arquivo": relative, "bytes": dest.stat().st_size, "sha256": sha256_file(dest)}
        )
    return listing


@dataclass
class _JsonDiffs:
    different: list[str] = field(default_factory=list)
    tolerated: list[float] = field(default_factory=list)


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _walk(a: Any, b: Any, path: str, out: _JsonDiffs) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            if key in a and key in b:
                _walk(a[key], b[key], f"{path}.{key}", out)
            else:
                out.different.append(f"{path}.{key}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.different.append(f"{path} (tamanho {len(a)} != {len(b)})")
            return
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            _walk(x, y, f"{path}[{i}]", out)
    elif _is_number(a) and _is_number(b) and (isinstance(a, float) or isinstance(b, float)):
        fa, fb = float(a), float(b)
        if fa == fb or (math.isnan(fa) and math.isnan(fb)):
            return
        relative = abs(fa - fb) / max(abs(fa), abs(fb))
        if relative <= RTOL:
            out.tolerated.append(relative)
        else:
            out.different.append(path)
    elif a != b:
        out.different.append(path)


def json_differences(a: Any, b: Any) -> tuple[list[str], list[float]]:
    """Compara dois documentos JSON já lidos, campo a campo, a partir da raiz `$`.

    Returns:
        Os caminhos que diferem e os desvios relativos tolerados (até `RTOL`).
    """
    out = _JsonDiffs()
    _walk(a, b, "$", out)
    return out.different, out.tolerated


def _json_status(reference: Path, candidate: Path) -> tuple[str, str]:
    out = _JsonDiffs(
        *json_differences(
            json.loads(reference.read_text(encoding="utf-8")),
            json.loads(candidate.read_text(encoding="utf-8")),
        )
    )
    if out.different:
        return DIFFERENT, f"{len(out.different)} valores diferentes: " + ", ".join(
            out.different[:10]
        )
    if out.tolerated:
        return (
            EQUAL_WITHIN_TOLERANCE,
            f"{len(out.tolerated)} números com desvio relativo de até {max(out.tolerated):.1e}",
        )
    return EQUAL, ""


def _sorted(df: pd.DataFrame, order: list[str]) -> pd.DataFrame:
    if not order:
        return df.reset_index(drop=True)
    return df.sort_values(order, kind="mergesort", na_position="last").reset_index(drop=True)


def compare_frames(reference: pd.DataFrame, candidate: pd.DataFrame) -> tuple[str, str]:
    """Compara duas tabelas sem depender da ordem das linhas."""
    if list(reference.columns) != list(candidate.columns):
        return DIFFERENT, f"colunas: {list(reference.columns)} != {list(candidate.columns)}"
    types = [c for c in reference.columns if reference[c].dtype != candidate[c].dtype]
    if types:
        return DIFFERENT, f"tipos diferentes em {types}"
    if len(reference) != len(candidate):
        return DIFFERENT, f"linhas: {len(reference)} != {len(candidate)}"
    floats = [c for c in reference.columns if pd.api.types.is_float_dtype(reference[c])]
    keys = [c for c in reference.columns if c not in floats]
    a, b = _sorted(reference, keys + floats), _sorted(candidate, keys + floats)
    mismatched = [c for c in keys if not a[c].equals(b[c])]
    if mismatched:
        return DIFFERENT, f"valores diferentes em {mismatched}"
    worst = 0.0
    for column in floats:
        x = a[column].to_numpy(dtype="float64", na_value=np.nan)
        y = b[column].to_numpy(dtype="float64", na_value=np.nan)
        same = (x == y) | (np.isnan(x) & np.isnan(y))
        if same.all():
            continue
        close = np.isclose(x, y, rtol=RTOL, atol=0.0, equal_nan=True)
        if not close.all():
            return DIFFERENT, f"valores diferentes em {column} ({int((~close).sum())} linhas)"
        scale = np.maximum(np.abs(x), np.abs(y))[~same]
        worst = max(worst, float((np.abs(x - y)[~same] / scale).max()))
    if worst > 0:
        return EQUAL_WITHIN_TOLERANCE, f"desvio relativo máximo {worst:.1e}"
    return EQUAL, ""


def _read_table(path: Path) -> pd.DataFrame:
    if path.suffix == ".gpkg":
        gdf = gpd.read_file(path, engine="pyogrio")
        df = pd.DataFrame(gdf.drop(columns="geometry"))
        df["geometry_wkb"] = gdf.geometry.to_wkb(hex=True)
        return df
    return pd.read_parquet(path)


def compare_artifact(reference_root: Path, project_root: Path, relative: str) -> ArtifactDiff:
    reference, candidate = reference_root / relative, project_root / relative
    if not reference.exists() or not candidate.exists():
        side = "referência" if not reference.exists() else "regenerado"
        return ArtifactDiff(relative, MISSING, f"sem o arquivo {side}")
    if reference.suffix == ".json":
        status, detail = _json_status(reference, candidate)
    else:
        status, detail = compare_frames(_read_table(reference), _read_table(candidate))
    return ArtifactDiff(relative, status, detail)


def run_regression(
    reference_root: Path, project_root: Path, artifacts: Sequence[str] = ARTIFACTS
) -> list[ArtifactDiff]:
    return [compare_artifact(reference_root, project_root, a) for a in artifacts]


def regression_passed(diffs: Sequence[ArtifactDiff]) -> bool:
    return all(d.status in (EQUAL, EQUAL_WITHIN_TOLERANCE) for d in diffs)
