"""GET /v1/states e as rotas de cada estado (D-054). Sigla em minúsculas: /v1/states/sp."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response

from luzometro_api.application.use_cases.get_meta import GetMeta
from luzometro_api.application.use_cases.get_state import GetState
from luzometro_api.application.use_cases.list_state_municipalities import ListStateMunicipalities
from luzometro_api.application.use_cases.list_states import ListStates
from luzometro_api.presentation.caching import versioned_json
from luzometro_api.presentation.dependencies import (
    list_states_use_case,
    meta_use_case,
    state_municipalities_use_case,
    state_use_case,
)
from luzometro_api.presentation.routes import ERRORS, read_route
from luzometro_api.presentation.schemas.state import StateResponse
from luzometro_api.presentation.schemas.state_meta import StateMetaResponse
from luzometro_api.presentation.schemas.state_municipalities import (
    StateMunicipalityListResponse,
    StateMunicipalityOut,
)
from luzometro_api.presentation.schemas.states import StateListResponse, StateSummaryOut

router = APIRouter(tags=["estados"])
StateCode = Annotated[str, Path(description="Sigla do estado em minúsculas", examples=["sp"])]
STATE_ERRORS = {404: ERRORS[404], 503: ERRORS[503]}


@read_route(router, "/states", response_model=StateListResponse, summary="Estados com dados")
def list_states(
    request: Request, use_case: Annotated[ListStates, Depends(list_states_use_case)]
) -> Response:
    result = use_case.execute()
    return versioned_json(
        request,
        result.version,
        lambda: StateListResponse(items=[StateSummaryOut.model_validate(s) for s in result.value]),
    )


@read_route(
    router,
    "/states/{uf}",
    response_model=StateResponse,
    responses=STATE_ERRORS,
    summary="Visão do estado",
)
def get_state(
    request: Request,
    uf: StateCode,
    use_case: Annotated[GetState, Depends(state_use_case)],
) -> Response:
    result = use_case.execute(uf)
    return versioned_json(
        request, result.version, lambda: StateResponse.model_validate(result.value)
    )


@read_route(
    router,
    "/states/{uf}/meta",
    response_model=StateMetaResponse,
    responses=STATE_ERRORS,
    summary="Metadados do estado",
)
def get_state_meta(
    request: Request,
    uf: StateCode,
    use_case: Annotated[GetMeta, Depends(meta_use_case)],
) -> Response:
    result = use_case.execute(uf)
    return versioned_json(
        request, result.version, lambda: StateMetaResponse.model_validate(result.value)
    )


@read_route(
    router,
    "/states/{uf}/municipalities",
    response_model=StateMunicipalityListResponse,
    responses=STATE_ERRORS,
    summary="Cidades do estado, com e sem ficha",
)
def list_state_municipalities(
    request: Request,
    uf: StateCode,
    use_case: Annotated[ListStateMunicipalities, Depends(state_municipalities_use_case)],
) -> Response:
    result = use_case.execute(uf)
    return versioned_json(
        request,
        result.version,
        lambda: StateMunicipalityListResponse(
            items=[StateMunicipalityOut.from_domain(c) for c in result.value]
        ),
    )
