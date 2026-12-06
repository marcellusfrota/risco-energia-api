"""Política de CORS: o front fica em outra origem (spec §5.4).

Só leitura e sem credenciais. As origens vêm validadas da configuração. CORS não é
autenticação: os dados são públicos, e clientes fora do navegador leem a API de qualquer jeito.
"""

import logging
from collections.abc import Sequence

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

logger = logging.getLogger(__name__)

ALLOWED_METHODS = ("GET", "HEAD", "OPTIONS")
EXPOSED_HEADERS = ("ETag",)
PREFLIGHT_MAX_AGE_S = 600


def install_cors(app: FastAPI, origins: Sequence[str]) -> None:
    if "*" in origins:  # a configuração já recusa; aqui é a última barreira
        raise ValueError("CORS com '*' não é permitido: liste as origens do front.")
    if not origins:
        logger.warning("cors.disabled reason=nenhuma origem configurada")
        return
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_methods=list(ALLOWED_METHODS),
        allow_headers=[],
        allow_credentials=False,
        expose_headers=list(EXPOSED_HEADERS),
        max_age=PREFLIGHT_MAX_AGE_S,
    )
    logger.info("cors.enabled origins=%s", ",".join(origins))
