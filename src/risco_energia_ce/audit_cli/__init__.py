"""Subcomando `risco audit`: importar os módulos registra os comandos no `app`."""

from risco_energia_ce.audit_cli import interruptions, prevalence, regression, snapshot  # noqa: F401
from risco_energia_ce.audit_cli.app import app

__all__ = ["app"]
