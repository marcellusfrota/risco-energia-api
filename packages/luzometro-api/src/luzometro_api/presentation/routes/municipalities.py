"""GET /v1/municipalities (Ceará, a rota antiga, D-054) e /v1/municipalities/{code} (qualquer
estado, pelo prefixo do IBGE)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response

from luzometro_api.application.use_cases.get_municipality import GetMunicipality
from luzometro_api.application.use_cases.list_municipalities import ListMunicipalities
from luzometro_api.domain.states import LEGACY_STATE
from luzometro_api.presentation.caching import versioned_json
from luzometro_api.presentation.dependencies import (
    list_municipalities_use_case,
    municipality_use_case,
)
from luzometro_api.presentation.routes import ERRORS, read_route
from luzometro_api.presentation.schemas.municipality import (
    MunicipalityListResponse,
    MunicipalityResponse,
    MunicipalitySummaryOut,
)

router = APIRouter(tags=["dados"])


@read_route(
    router,
    "/municipalities",
    response_model=MunicipalityListResponse,
    responses={503: ERRORS[503]},
    summary="Municípios em ordem alfabética",
)
def list_municipalities(
    request: Request,
    use_case: Annotated[ListMunicipalities, Depends(list_municipalities_use_case)],
) -> Response:
    result = use_case.execute(LEGACY_STATE)
    return versioned_json(
        request,
        result.version,
        lambda: MunicipalityListResponse(
            items=[MunicipalitySummaryOut.model_validate(m) for m in result.value]
        ),
    )


@read_route(
    router,
    "/municipalities/{code}",
    response_model=MunicipalityResponse,
    responses=ERRORS,
    summary="Ficha de um município",
)
def get_municipality(
    request: Request,
    code: Annotated[str, Path(description="Código do IBGE, 7 dígitos", examples=["2304400"])],
    use_case: Annotated[GetMunicipality, Depends(municipality_use_case)],
) -> Response:
    result = use_case.execute(code)
    return versioned_json(
        request, result.version, lambda: MunicipalityResponse.model_validate(result.value)
    )
