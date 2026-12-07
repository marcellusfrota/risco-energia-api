"""Cache HTTP: ETag com a versão dos dados, `Cache-Control` e 304 quando nada mudou.

Dados: 5 minutos de cache; depois, o CloudFront (D-040) pode servir a cópia guardada por mais
60 s enquanto busca a nova, e por até um dia se a API falhar. Fotos: o nome é o hash do
conteúdo, então nunca mudam.
"""

from collections.abc import Callable

from fastapi import Request, Response
from pydantic import BaseModel

CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=60, stale-if-error=86400"
IMMUTABLE = "public, max-age=31536000, immutable"
NO_STORE = "no-store"
JSON = "application/json"


def etag_for(version: str) -> str:
    return f'"{version}"'


def _matches(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    tags = {t.strip().removeprefix("W/") for t in if_none_match.split(",")}
    return "*" in tags or etag in tags


def json_response(payload: BaseModel, headers: dict[str, str] | None = None) -> Response:
    return Response(payload.model_dump_json(by_alias=True), media_type=JSON, headers=headers)


def versioned(
    request: Request,
    version: str,
    build: Callable[[], Response],
    cache_control: str = CACHE_CONTROL,
) -> Response:
    """304 se o cliente já tem esta versão; senão, a resposta de `build` com o ETag."""
    headers = {"ETag": etag_for(version), "Cache-Control": cache_control}
    if _matches(request.headers.get("if-none-match"), headers["ETag"]):
        return Response(status_code=304, headers=headers)
    response = build()
    response.headers.update(headers)
    return response


def versioned_json(request: Request, version: str, build: Callable[[], BaseModel]) -> Response:
    """Como `versioned`, montando o JSON só quando precisa."""
    return versioned(request, version, lambda: json_response(build()))
