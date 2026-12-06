"""Formato único de erro, para a documentação OpenAPI."""

from luzometro_api.presentation.schemas.base import ApiModel


class ErrorBody(ApiModel):
    code: str
    message: str


class ErrorResponse(ApiModel):
    error: ErrorBody
