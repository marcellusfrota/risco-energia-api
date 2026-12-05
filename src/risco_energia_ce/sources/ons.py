"""Dados abertos do ONS (CKAN em dados.ons.org.br): curva de carga horária (D-032).

Os endereços dos arquivos vêm do catálogo (`package_show`), nunca montados à mão. Licença:
CC-BY (citar o ONS). Cada arquivo baixado é registrado com URL, data de acesso e sha256.
"""

import hashlib
import logging
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import httpx

from risco_energia_ce.errors import SourceUnavailableError
from risco_energia_ce.sources.http import utc_now_iso

logger = logging.getLogger(__name__)

ONS_CKAN_URL = "https://dados.ons.org.br/api/3/action"
LOAD_DATASET = "curva-carga"
_YEAR_RE = re.compile(r"(\d{4})")


def package_resources(client: httpx.Client, dataset: str) -> list[dict[str, Any]]:
    """Recursos de um conjunto do catálogo do ONS."""
    try:
        response = client.get(f"{ONS_CKAN_URL}/package_show", params={"id": dataset})
        response.raise_for_status()
        result = response.json()["result"]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise SourceUnavailableError(f"Catálogo do ONS indisponível ({dataset}): {exc}") from exc
    resources: list[dict[str, Any]] = result.get("resources") or []
    return resources


def yearly_parquet(resources: Iterable[dict[str, Any]], years: Iterable[int]) -> dict[int, str]:
    """URL do Parquet de cada ano pedido, lida do nome do recurso ('CurvaCarga-2019')."""
    wanted = set(years)
    found: dict[int, str] = {}
    for res in resources:
        if (res.get("format") or "").upper() != "PARQUET":
            continue
        match = _YEAR_RE.search(str(res.get("name") or ""))
        if match and int(match.group(1)) in wanted:
            found[int(match.group(1))] = str(res["url"])
    missing = sorted(wanted - set(found))
    if missing:
        raise SourceUnavailableError(f"Sem Parquet no catálogo do ONS para: {missing}")
    return dict(sorted(found.items()))


def download_years(
    client: httpx.Client, urls: dict[int, str], out_dir: Path
) -> list[dict[str, object]]:
    """Baixa um arquivo por ano para `out_dir` e devolve o registro de cada um."""
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    for year, url in urls.items():
        accessed = utc_now_iso()
        try:
            response = client.get(url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise SourceUnavailableError(f"Falha ao baixar {url}: {exc}") from exc
        path = out_dir / url.rsplit("/", 1)[-1]
        path.write_bytes(response.content)
        records.append(
            {
                "ano": year,
                "arquivo": path.name,
                "url": url,
                "acesso": accessed,
                "bytes": len(response.content),
                "sha256": hashlib.sha256(response.content).hexdigest(),
            }
        )
    logger.info("ons.download files=%d", len(records))
    return records
