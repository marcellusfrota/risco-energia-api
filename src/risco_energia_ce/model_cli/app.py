"""Subcomando `risco model` (Fase 2, desenho §6): painel, validação e holdout por estado.

Só orquestra: a lógica fica em `modeling/` e `validation/`.
"""

import logging

import typer

app = typer.Typer(
    no_args_is_help=True,
    help="Fase 2 (D-045): painel, validação e holdout do modelo por estado.",
)
logger = logging.getLogger("risco_energia_ce.model")
