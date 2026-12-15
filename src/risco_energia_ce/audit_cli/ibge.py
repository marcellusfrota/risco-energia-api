"""Lista de municípios da UF, para medir a cobertura (desenho §5, etapa 5)."""

from typing import Annotated

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.sources.http import make_client
from risco_energia_ce.sources.ibge_localities import fetch_municipalities, write_with_record


@app.command("ibge-municipalities")
def ibge_municipalities_cmd(state: Annotated[str, typer.Option("--state")]) -> None:
    """Baixa a lista de municípios da UF na API de localidades do IBGE, com registro."""
    region = get_region(state)
    path = RegionPaths(region).municipalities
    try:
        with make_client() as client:
            result = fetch_municipalities(client, region.ibge_prefix)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro no IBGE: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    record = write_with_record(result, path)
    typer.echo(f"{len(result.municipalities)} municípios em {path} (sha256 {record['sha256']})")
