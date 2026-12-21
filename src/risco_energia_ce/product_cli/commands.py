"""`risco product rebuild` e `risco product publish` (D-054 §5.3, §5.6 e §5.8).

Só orquestra: a lógica fica em `product/state_build.py`.
"""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, write_json
from risco_energia_ce.config import PRODUCT_STATE, PUBLICATION_DIR, REPORTS_DIR
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.product.distributors_report import build_distributors_report
from risco_energia_ce.product.publication_regression import publication_differences
from risco_energia_ce.product.region_product import product_connection
from risco_energia_ce.product.site_build import assemble_site
from risco_energia_ce.product.state_build import (
    ce_site_inputs,
    ce_snapshot,
    publish_ce,
    publish_sp,
    rebuild_sp,
)
from risco_energia_ce.product.update import load_state
from risco_energia_ce.product_cli.app import app, logger
from risco_energia_ce.product_cli.measure import measured
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.reporting.distributors_report import render_distributors_report

MEASUREMENT = REPORTS_DIR / "sp_produto_medicao.json"
STATES = ("ce", "sp")


def measurement_step(state: str, label: str | None) -> str:
    """Nome da etapa de `publish` na medição: `publish_<uf>`, com o rótulo como sufixo."""
    return f"publish_{state}_{label}" if label else f"publish_{state}"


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
    saida: Annotated[
        Path | None,
        typer.Option(help="Pasta de saída (padrão: data/produto/publicacao/)."),
    ] = None,
    medir: Annotated[bool, typer.Option(help="Grava tempo e memória em reports/.")] = False,
    rotulo: Annotated[
        str | None, typer.Option(help="Sufixo da etapa na medição (com --medir).")
    ] = None,
) -> None:
    """Monta, confere e grava `<saida>/<uf>.json` (esquema 3, com a página de cada
    distribuidora). Sem `--saida`, grava em `data/produto/publicacao/`, que a API lê."""
    if state not in STATES:
        typer.echo(f"Estado desconhecido: {state}; há: {', '.join(STATES)}.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    today = date.fromisoformat(hoje) if hoje else date.today()
    out_dir = saida if saida is not None else PUBLICATION_DIR
    step = measurement_step(state, rotulo)
    record: dict[str, Any] = {}
    con = product_connection() if state == "sp" else connect()
    try:
        with measured(record, step):
            if state == "sp":
                path = publish_sp(con, today, datetime.now(UTC), out_dir)
            else:
                inputs = ce_site_inputs(product=True)
                content = assemble_site(con, inputs, today)
                path = publish_ce(
                    con, content, inputs, ce_snapshot(product=True), datetime.now(UTC), out_dir
                )
    except RiscoEnergiaError as exc:
        logger.error("product.publish.failed state=%s error=%s", state, exc)
        typer.echo(f"Erro: {exc}; o arquivo anterior continua.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    if medir:
        _save_measurement(step, record)
    typer.echo(f"{path} ({path.stat().st_size} B); {record[step]['segundos']} s")


@app.command("compare")
def compare_cmd(
    antes: Annotated[Path, typer.Option(help="Publicação anterior (JSON).")],
    depois: Annotated[Path, typer.Option(help="Publicação nova (JSON).")],
) -> None:
    """Compara duas publicações campo a campo, fora da versão, da data e das páginas das
    distribuidoras. Sai com código 1 se houver diferença."""
    different = publication_differences(
        json.loads(antes.read_text(encoding="utf-8")),
        json.loads(depois.read_text(encoding="utf-8")),
    )
    if not different:
        typer.echo("sem diferenças")
        return
    typer.echo(f"{len(different)} diferenças:")
    for path in different:
        typer.echo(f"  {path}")
    raise typer.Exit(1)


@app.command("distributors-report")
def distributors_report_cmd(
    publicacoes: Annotated[
        Path, typer.Option(help="Pasta com `ce.json` e `sp.json` do esquema 3 (de teste).")
    ],
    referencia: Annotated[
        Path,
        typer.Option(help="Pasta com as publicações anteriores, para tamanho e regressão."),
    ] = PUBLICATION_DIR,
) -> None:
    """Grava `reports/f3_distribuidoras.json` e `.md`, a conferência dos números da página
    da distribuidora antes de qualquer tela."""
    try:
        report = build_distributors_report(connect(), publicacoes, referencia, datetime.now(UTC))
    except RiscoEnergiaError as exc:
        logger.error("product.distributors_report.failed error=%s", exc)
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    write_json(REPORTS_DIR / "f3_distribuidoras.json", report)
    md = REPORTS_DIR / "f3_distribuidoras.md"
    md.write_text(render_distributors_report(report), encoding="utf-8")
    sizes = ", ".join(f"{uf}: {t['soma_paginas']} B" for uf, t in report["tamanhos"].items())
    typer.echo(f"{md}; páginas {sizes}")
