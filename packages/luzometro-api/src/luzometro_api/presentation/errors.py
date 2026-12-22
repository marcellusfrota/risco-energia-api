"""Tratador central: todo erro sai como `{"error": {"code", "message"}}`, sem rastro de pilha."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from luzometro_api.domain.errors import (
    DistributorNotFoundError,
    DistributorPagesUnavailableError,
    InvalidMunicipalityCodeError,
    LuzometroError,
    MunicipalityNotFoundError,
    MunicipalityWithoutSheetError,
    PhotoNotFoundError,
    ProductStoreUnavailableError,
    SnapshotUnavailableError,
    UnknownStateError,
)
from luzometro_api.presentation.caching import NO_STORE

logger = logging.getLogger(__name__)

DOMAIN_STATUS: dict[type[LuzometroError], int] = {
    SnapshotUnavailableError: 503,
    InvalidMunicipalityCodeError: 422,
    MunicipalityNotFoundError: 404,
    MunicipalityWithoutSheetError: 404,
    UnknownStateError: 404,
    DistributorPagesUnavailableError: 404,
    DistributorNotFoundError: 404,
    PhotoNotFoundError: 404,
    ProductStoreUnavailableError: 503,
}
HTTP_ERRORS = {
    404: ("not_found", "Endereço não encontrado."),
    405: ("method_not_allowed", "Esta API só aceita leitura (GET e HEAD)."),
}


def error_response(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers={**(headers or {}), "Cache-Control": NO_STORE},
    )


async def _domain(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, LuzometroError)
    status = DOMAIN_STATUS.get(type(exc), 500)
    return error_response(status, exc.code, exc.message)


async def _validation(request: Request, exc: Exception) -> JSONResponse:
    return error_response(422, "invalid_request", "Pedido inválido.")


async def _http(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    code, message = HTTP_ERRORS.get(exc.status_code, ("http_error", "Pedido não atendido."))
    return error_response(exc.status_code, code, message, dict(exc.headers or {}))


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("api.unexpected path=%s", request.url.path, exc_info=exc)
    return error_response(500, "internal_error", LuzometroError.default_message)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LuzometroError, _domain)
    app.add_exception_handler(RequestValidationError, _validation)
    app.add_exception_handler(HTTPException, _http)
    app.add_exception_handler(Exception, _unexpected)
