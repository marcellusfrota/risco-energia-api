"""`risco product rebuild` e `risco product publish` (D-054 §5.3, §5.6 e §5.8).

Só orquestra: a lógica fica em `product/state_build.py`.
"""

import json
from datetime import UTC, date, datetime
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, write_json
from risco_energia_ce.config import PRODUCT_STATE, REPORTS_DIR
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.product.region_product import product_connection
from risco_energia_ce.product.site_build import assemble_site
from risco_energia_ce.product.state_build import ce_site_inputs, publish_ce, publish_sp, rebuild_sp
from risco_energia_ce.product.update import load_state
from risco_energia_ce.product_cli.app import app, logger
from risco_energia_ce.product_cli.measure import measured
from risco_energia_ce.profiling.columns import connect

MEASUREMENT = REPORTS_DIR / "sp_produto_medicao.json"
STATES = ("ce", "sp")


def _save_measurement(step: str, values: dict[str, Any]) -> None:
    data = json.loads(MEASUREMENT.read_text(encoding="utf-8")) if MEASUREMENT.exists() else {}
    data[step] = {**values[step], "medido_em": datetime.now(UTC).isoformat(timespec="seconds")}
    write_json(MEASUREMENT, data)


@app.command("rebuild")
def rebuild_cmd(
    state: Annotated[str, typer.Option("--state", help="Só `sp` tem dados próprios.")],
    medir: Annotated[bool, typer.Option(help="Grava tempo e memória em reports/.")] = False,
) -> None:
    """Remonta os dados do produto de SP com os arquivos da ANEEL que a rotina já baixou."""
    if state != "sp":
        typer.echo("Só SP tem dados próprios; o CE é montado por `risco update`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    record: dict[str, Any] = {}
    try:
        with measured(record, "rebuild"):
            version = rebuild_sp(product_connection(), load_state(PRODUCT_STATE), date.today())
    except RiscoEnergiaError as exc:
        logger.error("product.rebuild.failed error=%s", exc)
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    if medir:
        _save_measurement("rebuild", record)
    missing = {s: [m.isoformat() for m in ms] for s, ms in version.missing.items() if ms}
    typer.echo(
        f"SP: dados até {version.data_until}; meses sem dado {missing}; "
        f"{record['rebuild']['segundos']} s, pico {record['rebuild']['pico_memoria_bytes']} B"
    )


@app.command("publish")
def publish_cmd(
    state: Annotated[str, typer.Option("--state", help="`ce` ou `sp`.")],
    hoje: Annotated[str | None, typer.Option(help="Data de referência AAAA-MM-DD.")] = None,
    medir: Annotated[bool, typer.Option(help="Grava tempo e memória em reports/.")] = False,
) -> None:
    """Monta, confere e grava `data/produto/publicacao/<uf>.json` (esquema 2)."""
    if state not in STATES:
        typer.echo(f"Estado desconhecido: {state}; há: {', '.join(STATES)}.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    today = date.fromisoformat(hoje) if hoje else date.today()
    step = f"publish_{state}"
    record: dict[str, Any] = {}
    con = product_connection() if state == "sp" else connect()
    try:
        with measured(record, step):
            if state == "sp":
                path = publish_sp(con, today, datetime.now(UTC))
            else:
                content = assemble_site(con, ce_site_inputs(product=True), today)
                path = publish_ce(con, content, datetime.now(UTC))
    except RiscoEnergiaError as exc:
        logger.error("product.publish.failed state=%s error=%s", state, exc)
        typer.echo(f"Erro: {exc}; o arquivo anterior continua.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    if medir:
        _save_measurement(step, record)
    typer.echo(f"{path} ({path.stat().st_size} B); {record[step]['segundos']} s")
