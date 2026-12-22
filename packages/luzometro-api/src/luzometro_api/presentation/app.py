"""Fábrica do app FastAPI. Recebe as portas prontas; não sabe de onde vêm os dados."""

from collections.abc import Sequence

from fastapi import FastAPI

from luzometro_api.application.ports import PhotoStore, ProductReader, StateReaders
from luzometro_api.presentation.cors import install_cors
from luzometro_api.presentation.dependencies import Services
from luzometro_api.presentation.errors import install_error_handlers
from luzometro_api.presentation.paths import API_PREFIX
from luzometro_api.presentation.routes import (
    distributors,
    health,
    meta,
    municipalities,
    showcase,
    state,
    states,
)
from luzometro_api.presentation.security import SecurityHeadersMiddleware

DESCRIPTION = (
    "API só de leitura do Luzômetro: estimativas de interrupções não programadas de energia no "
    "Ceará e em São Paulo, feitas com dados públicos. Não é aviso oficial e não tem relação com "
    "as distribuidoras nem com a ANEEL."
)


def create_app(
    readers: StateReaders,
    products: ProductReader,
    photos: PhotoStore,
    *,
    advertiser_form_url: str | None = None,
    cors_origins: Sequence[str] = (),
    docs_enabled: bool = False,
) -> FastAPI:
    """Monta o app. Os números de risco vêm de `readers`, um por estado (D-054); a vitrine, de
    `products` e `photos` (D-039): uma fonte não depende da outra."""
    app = FastAPI(
        title="Luzômetro API",
        version="1",
        description=DESCRIPTION,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.services = Services(
        readers=readers, products=products, photos=photos, advertiser_form_url=advertiser_form_url
    )
    install_error_handlers(app)
    for module in (health, meta, state, municipalities, states, distributors, showcase):
        app.include_router(module.router, prefix=API_PREFIX)
    install_cors(app, cors_origins)
    # Adicionado por último, fica por fora: vale também para as respostas do CORS.
    app.add_middleware(SecurityHeadersMiddleware)
    return app
