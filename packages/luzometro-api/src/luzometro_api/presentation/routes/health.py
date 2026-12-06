"""GET /v1/health: sempre 200, para o monitor ler o estado."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from luzometro_api.application.use_cases.get_health import GetHealth
from luzometro_api.presentation.caching import NO_STORE, json_response
from luzometro_api.presentation.dependencies import health_use_case
from luzometro_api.presentation.routes import read_route
from luzometro_api.presentation.schemas.health import HealthResponse

router = APIRouter(tags=["serviço"])


@read_route(router, "/health", response_model=HealthResponse, summary="Estado do serviço")
def health(use_case: Annotated[GetHealth, Depends(health_use_case)]) -> Response:
    payload = HealthResponse.model_validate(use_case.execute())
    return json_response(payload, {"Cache-Control": NO_STORE})
