"""Subcomando `risco model`: importar os módulos registra os comandos no `app`."""

from risco_energia_ce.model_cli import gaps, holdout, panel, validate  # noqa: F401
from risco_energia_ce.model_cli.app import app

__all__ = ["app"]
