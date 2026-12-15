"""Subcomando `risco audit`: importar os módulos registra os comandos no `app`."""

from risco_energia_ce.audit_cli import (  # noqa: F401
    ibge,
    interruptions,
    localizable,
    municipalities,
    network,
    prevalence,
    regression,
    report,
    snapshot,
)
from risco_energia_ce.audit_cli.app import app

__all__ = ["app"]
