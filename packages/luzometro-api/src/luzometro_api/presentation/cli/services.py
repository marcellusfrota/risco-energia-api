"""O que a linha de comando recebe da raiz de composição (`admin.py`)."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import typer

from luzometro_api.application.bundle import BundleStore
from luzometro_api.application.history import ForecastRecordSource
from luzometro_api.application.ports import PhotoLibrary, ProductRepository
from luzometro_api.application.publishing import DatabaseExport, ObjectStore, PublicationSource
from luzometro_api.domain.errors import LuzometroError, ProductStoreUnavailableError

STORE_HINT = (
    "Confira LUZOMETRO_DATABASE_URL. Se o banco é novo, rode antes `luzometro-admin db upgrade`."
)
PUBLISH_REMINDER = "Para levar a mudança ao site, rode `luzometro-admin products publish`."


@dataclass(frozen=True)
class PublishingServices:
    """Envio ao bucket de dados (D-040). O cliente do armazenamento só é criado quando um envio
    precisa dele: o cadastro funciona sem credenciais da AWS."""

    open_store: Callable[[], ObjectStore]
    publication: PublicationSource
    records: ForecastRecordSource  # chances por circuito, para o histórico (D-066)
    export_database: DatabaseExport


@dataclass(frozen=True)
class AdminServices:
    products: ProductRepository
    photos: PhotoLibrary
    upgrade_database: Callable[[], str]  # devolve a revisão do esquema depois da atualização
    publishing: PublishingServices
    open_bundle: Callable[[], BundleStore]  # conjunto da rotina na nuvem (D-066)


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


def describe_size(size: int) -> str:
    return f"{size / 1024:.0f} KB" if size >= 1024 else f"{size} bytes"
