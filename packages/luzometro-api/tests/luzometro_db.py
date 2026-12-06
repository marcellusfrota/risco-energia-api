"""Banco SQLite temporário para os testes do adaptador e da linha de comando."""

from pathlib import Path


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"
