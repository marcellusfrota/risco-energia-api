"""GET /v1/meta: metadados do Ceará, a rota antiga (D-054). Por estado: /v1/states/{uf}/meta."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from luzometro_api.application.use_cases.get_meta import GetMeta
from luzometro_api.domain.states import LEGACY_STATE
from luzometro_api.presentation.caching import versioned_json
from luzometro_api.presentation.dependencies import meta_use_case
from luzometro_api.presentation.routes import ERRORS, read_route
from luzometro_api.presentation.schemas.meta import MetaResponse

router = APIRouter(tags=["dados"])


@read_route(
    router,
    "/meta",
    response_model=MetaResponse,
    responses={503: ERRORS[503]},
    summary="Metadados da publicação",
)
def meta(request: Request, use_case: Annotated[GetMeta, Depends(meta_use_case)]) -> Response:
    result = use_case.execute(LEGACY_STATE)
    return versioned_json(
        request, result.version, lambda: MetaResponse.model_validate(result.value)
    )
