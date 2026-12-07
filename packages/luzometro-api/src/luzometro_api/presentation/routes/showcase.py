"""GET /v1/showcase e /v1/showcase/photos/{name} (aba Produtos, D-037)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from luzometro_api.application.use_cases.get_showcase import GetShowcase
from luzometro_api.application.use_cases.get_showcase_photo import GetShowcasePhoto
from luzometro_api.presentation.caching import IMMUTABLE, versioned, versioned_json
from luzometro_api.presentation.dependencies import showcase_photo_use_case, showcase_use_case
from luzometro_api.presentation.paths import PHOTO_ROUTE
from luzometro_api.presentation.routes import ERRORS, read_route
from luzometro_api.presentation.schemas.showcase import ShowcaseResponse

router = APIRouter(tags=["vitrine"])


@read_route(
    router,
    "/showcase",
    response_model=ShowcaseResponse,
    responses={503: ERRORS[503]},
    summary="Produtos e formulário de anunciantes",
)
def showcase(
    request: Request, use_case: Annotated[GetShowcase, Depends(showcase_use_case)]
) -> Response:
    result = use_case.execute()
    return versioned_json(
        request, result.version, lambda: ShowcaseResponse.from_domain(result.value)
    )


@read_route(
    router,
    PHOTO_ROUTE,
    response_class=Response,
    responses={200: {"content": {"image/webp": {}, "image/jpeg": {}, "image/png": {}}}, **ERRORS},
    summary="Foto de um produto",
)
def showcase_photo(
    request: Request,
    name: str,
    use_case: Annotated[GetShowcasePhoto, Depends(showcase_photo_use_case)],
) -> Response:
    result = use_case.execute(name)
    photo = result.value
    return versioned(
        request,
        result.version,
        lambda: Response(photo.content, media_type=photo.media_type),
        cache_control=IMMUTABLE,
    )
