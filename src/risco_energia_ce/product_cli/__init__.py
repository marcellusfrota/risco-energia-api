"""Subcomando `risco product`: importar os módulos registra os comandos no `app`."""

from risco_energia_ce.product_cli import commands, routine  # noqa: F401
from risco_energia_ce.product_cli.app import app

__all__ = ["app"]
