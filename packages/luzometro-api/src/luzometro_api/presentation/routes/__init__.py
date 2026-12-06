"""Rotas /v1, uma por recurso. Sem regra de negócio: caso de uso → esquema de resposta."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter

from luzometro_api.presentation.schemas.errors import ErrorResponse

ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "Não encontrado"},
    422: {"model": ErrorResponse, "description": "Pedido inválido"},
    503: {"model": ErrorResponse, "description": "Dados indisponíveis"},
}


def read_route[F: Callable[..., Any]](
    router: APIRouter, path: str, **options: Any
) -> Callable[[F], F]:
    """Registra GET (documentado) e HEAD (fora da documentação, para não repetir o
    `operationId`) para o mesmo endpoint. A API só tem leitura."""

    def register(endpoint: F) -> F:
        router.add_api_route(path, endpoint, methods=["HEAD"], include_in_schema=False, **options)
        router.add_api_route(path, endpoint, methods=["GET"], **options)
        return endpoint

    return register
