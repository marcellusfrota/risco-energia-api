"""GET /v1/state: visão do Ceará, a rota antiga (D-054). Por estado: /v1/states/{uf}."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from luzometro_api.application.use_cases.get_state import GetState
from luzometro_api.domain.states import LEGACY_STATE
from luzometro_api.presentation.caching import versioned_json
from luzometro_api.presentation.dependencies import state_use_case
from luzometro_api.presentation.routes import ERRORS, read_route
from luzometro_api.presentation.schemas.state import StateResponse

router = APIRouter(tags=["dados"])


@read_route(
    router,
    "/state",
    response_model=StateResponse,
    responses={503: ERRORS[503]},
    summary="Visão do estado",
)
def state(request: Request, use_case: Annotated[GetState, Depends(state_use_case)]) -> Response:
    result = use_case.execute(LEGACY_STATE)
    return versioned_json(
        request, result.version, lambda: StateResponse.model_validate(result.value)
    )
