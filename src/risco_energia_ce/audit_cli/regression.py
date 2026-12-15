"""Comandos da regressão do Ceará (desenho §4.3 e §4.4)."""

from dataclasses import asdict

import typer

from risco_energia_ce.audit_cli.app import EXIT_FAILED, app, write_json
from risco_energia_ce.config import CE_REGRESSION_EVIDENCE, PROJECT_ROOT, REFERENCE_CE_DIR
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.sources.http import utc_now_iso
from risco_energia_ce.validation.regression import (
    RTOL,
    copy_reference,
    regression_passed,
    run_regression,
)


@app.command("ce-reference")
def ce_reference_cmd() -> None:
    """Copia os artefatos atuais do Ceará para data/referencia_ce (uma vez só)."""
    try:
        listing = copy_reference(PROJECT_ROOT, REFERENCE_CE_DIR)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro na cópia de referência: {exc}", err=True)
        raise typer.Exit(EXIT_FAILED) from exc
    write_json(REFERENCE_CE_DIR / "lista.json", {"criada_em": utc_now_iso(), "arquivos": listing})
    total = sum(int(item["bytes"]) for item in listing)
    typer.echo(f"{len(listing)} arquivos ({total} bytes) copiados para {REFERENCE_CE_DIR}")


@app.command("ce-regression")
def ce_regression_cmd() -> None:
    """Compara os artefatos regenerados do Ceará com a cópia de referência."""
    if not (REFERENCE_CE_DIR / "lista.json").exists():
        typer.echo("Sem cópia de referência: rode `risco audit ce-reference` antes.", err=True)
        raise typer.Exit(EXIT_FAILED)
    diffs = run_regression(REFERENCE_CE_DIR, PROJECT_ROOT)
    passed = regression_passed(diffs)
    write_json(
        CE_REGRESSION_EVIDENCE,
        {
            "comparado_em": utc_now_iso(),
            "rtol": RTOL,
            "passou": passed,
            "artefatos": [asdict(d) for d in diffs],
        },
    )
    for d in diffs:
        typer.echo(f"{d.status:>20}  {d.path}  {d.detail}")
    verdict = "passou" if passed else "FALHOU"
    typer.echo(f"Regressão: {verdict}. Evidência: {CE_REGRESSION_EVIDENCE}")
    if not passed:
        raise typer.Exit(EXIT_FAILED)
