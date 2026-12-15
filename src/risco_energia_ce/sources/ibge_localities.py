"""Municípios de uma UF pela API de localidades do IBGE (servicodados.ibge.gov.br).

É a mesma rota de `data/raw/ibge/municipios_ce.json` (acesso de 2026-12-01). O arquivo vai
para o disco como veio, com um registro de URL, data, tamanho e sha256 ao lado.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from risco_energia_ce.errors import CatalogFormatError, SourceUnavailableError
from risco_energia_ce.sources.http import utc_now_iso

IBGE_LOCALITIES_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"


@dataclass(frozen=True)
class MunicipalityList:
    url: str
    fetched_at: str
    last_modified: str | None
    content: bytes
    municipalities: list[tuple[str, str]]


def parse_municipalities(payload: object, ibge_prefix: str) -> list[tuple[str, str]]:
    """(código IBGE de 7 dígitos, nome), ordenado pelo código."""
    if not isinstance(payload, list):
        raise CatalogFormatError("A API de localidades não devolveu uma lista.")
    out: list[tuple[str, str]] = []
    for item in payload:
        if not isinstance(item, dict) or "id" not in item or "nome" not in item:
            raise CatalogFormatError(f"Município sem id ou nome: {item!r}")
        code = str(item["id"])
        if len(code) != 7 or not code.startswith(ibge_prefix):
            raise CatalogFormatError(f"Código {code} fora da UF {ibge_prefix}.")
        out.append((code, str(item["nome"])))
    if len({c for c, _ in out}) != len(out):
        raise CatalogFormatError("Códigos de município repetidos.")
    return sorted(out)


def fetch_municipalities(client: httpx.Client, ibge_prefix: str) -> MunicipalityList:
    url = IBGE_LOCALITIES_URL.format(uf=ibge_prefix)
    try:
        response = client.get(url)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise SourceUnavailableError(f"Falha ao ler {url}: {exc}") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise CatalogFormatError(f"{url} não devolveu JSON: {exc}") from exc
    return MunicipalityList(
        url=url,
        fetched_at=utc_now_iso(),
        last_modified=response.headers.get("last-modified"),
        content=response.content,
        municipalities=parse_municipalities(payload, ibge_prefix),
    )


def write_with_record(result: MunicipalityList, path: Path) -> dict[str, Any]:
    """Grava o arquivo como veio e, ao lado, `<nome>.registro.json` com a procedência."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(result.content)
    record = {
        "url": result.url,
        "acesso": result.fetched_at,
        "bytes": len(result.content),
        "sha256": hashlib.sha256(result.content).hexdigest(),
        "last_modified": result.last_modified,
        "arquivo": path.name,
    }
    path.with_name(path.name + ".registro.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return record


def load_municipalities(path: Path, ibge_prefix: str) -> list[tuple[str, str]]:
    return parse_municipalities(json.loads(path.read_text(encoding="utf-8")), ibge_prefix)
