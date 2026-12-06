"""Prefixo das rotas e endereços montados pela API."""

from urllib.parse import quote

API_PREFIX = "/v1"
PHOTO_ROUTE = "/showcase/photos/{name}"


def photo_path(name: str) -> str:
    return API_PREFIX + PHOTO_ROUTE.format(name=quote(name))
