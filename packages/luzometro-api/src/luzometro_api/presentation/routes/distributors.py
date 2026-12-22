"""Distribuidoras de cada estado (D-056): a listagem e a página. Código em minúsculas, como o
arquivo de publicação grava: /v1/states/sp/distributors/enel_sp."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response

from luzometro_api.application.use_cases.get_distributor import GetDistributor
from luzometro_api.application.use_cases.list_state_distributors import ListStateDistributors
from luzometro_api.presentation.caching import versioned_json
from luzometro_api.presentation.dependencies import (
    distributor_use_case,
    state_distributors_use_case,
)
from luzometro_api.presentation.routes import ERRORS, read_route
from luzometro_api.presentation.routes.states import STATE_ERRORS, StateCode
from luzometro_api.presentation.schemas.distributor_page import DistributorPageResponse
from luzometro_api.presentation.schemas.distributors import DistributorListResponse

router = APIRouter(tags=["distribuidoras"])
DistributorCode = Annotated[
    str,
    Path(
        pattern=r"^[a-z0-9_]{1,40}$",
        description="Código da distribuidora, em minúsculas",
        examples=["enel_sp"],
    ),
]
PAGE_ERRORS = {**STATE_ERRORS, 422: ERRORS[422]}


@read_route(
    router,
    "/states/{uf}/distributors",
    response_model=DistributorListResponse,
    responses=STATE_ERRORS,
    summary="Distribuidoras do estado, em ordem alfabética",
)
def list_state_distributors(
    request: Request,
    uf: StateCode,
    use_case: Annotated[ListStateDistributors, Depends(state_distributors_use_case)],
) -> Response:
    result = use_case.execute(uf)
    return versioned_json(
        request, result.version, lambda: DistributorListResponse.model_validate(result.value)
    )


@read_route(
    router,
    "/states/{uf}/distributors/{code}",
    response_model=DistributorPageResponse,
    responses=PAGE_ERRORS,
    summary="Página da distribuidora",
)
def get_distributor(
    request: Request,
    uf: StateCode,
    code: DistributorCode,
    use_case: Annotated[GetDistributor, Depends(distributor_use_case)],
) -> Response:
    result = use_case.execute(uf, code)
    return versioned_json(
        request, result.version, lambda: DistributorPageResponse.model_validate(result.value)
    )
