"""Subcomando `risco product`: dados e publicação do produto por estado (D-054)."""

import logging

import typer

app = typer.Typer(no_args_is_help=True, help="Produto por estado: dados de SP e publicações.")
logger = logging.getLogger("risco_energia_ce.product_cli")
