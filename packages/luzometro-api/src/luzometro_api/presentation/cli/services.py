"""O que a linha de comando recebe da raiz de composição (`admin.py`)."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import typer

from luzometro_api.application.ports import PhotoLibrary, ProductRepository
from luzometro_api.domain.errors import LuzometroError, ProductStoreUnavailableError

STORE_HINT = (
    "Confira LUZOMETRO_DATABASE_URL. Se o banco é novo, rode antes `luzometro-admin db upgrade`."
)


@dataclass(frozen=True)
class AdminServices:
    products: ProductRepository
    photos: PhotoLibrary
    upgrade_database: Callable[[], str]  # devolve a revisão do esquema depois da atualização


@contextmanager
def friendly_errors() -> Iterator[None]:
    """Erro esperado vira uma mensagem em pt-BR e código de saída 1, sem rastro de pilha."""
    try:
        yield
    except LuzometroError as exc:
        typer.echo(f"Erro: {exc.message}", err=True)
        if isinstance(exc, ProductStoreUnavailableError):
            typer.echo(STORE_HINT, err=True)
        raise typer.Exit(1) from exc


def read_file(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        typer.echo(f"Erro: não consegui ler {path} ({exc.strerror}).", err=True)
        raise typer.Exit(1) from exc
