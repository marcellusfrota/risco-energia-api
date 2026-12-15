"""Subcomando `risco audit` (Fase 2, D-045). Só orquestra: a lógica fica nos módulos."""

import json
import logging
from pathlib import Path
from typing import Any

import typer

app = typer.Typer(
    no_args_is_help=True,
    help="Fase 2 (D-045): regressão do Ceará e auditoria de novos estados.",
)
logger = logging.getLogger("risco_energia_ce.audit")

EXIT_FAILED = 1
EXIT_SOURCE_ERROR = 2


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
