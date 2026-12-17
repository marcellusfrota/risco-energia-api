"""Resposta de /v1/states/{uf}/municipalities: todas as cidades do estado (D-054). As
distribuidoras vêm pelo código; os nomes estão em /v1/states/{uf}/meta."""

from luzometro_api.domain.municipality import Municipality
from luzometro_api.domain.without_sheet import MunicipalityWithoutSheet, WithoutSheetReason
from luzometro_api.presentation.schemas.base import ApiModel
from luzometro_api.presentation.schemas.common import ChancesOut


class StateMunicipalityOut(ApiModel):
    """Cidade sem ficha: indicadores nulos e `without_sheet` com o motivo."""

    code: str
    name: str
    distributors: list[str]
    customers: int | None
    hours: float | None
    position: int | None
    chances: ChancesOut | None
    without_sheet: WithoutSheetReason | None

    @classmethod
    def from_domain(cls, item: Municipality | MunicipalityWithoutSheet) -> "StateMunicipalityOut":
        codes = [d.code for d in item.distributors]
        if isinstance(item, MunicipalityWithoutSheet):
            return cls(
                code=item.code,
                name=item.name,
                distributors=codes,
                customers=None,
                hours=None,
                position=None,
                chances=None,
                without_sheet=item.reason,
            )
        return cls(
            code=item.code,
            name=item.name,
            distributors=codes,
            customers=item.customers,
            hours=item.hours,
            position=item.position,
            chances=ChancesOut.model_validate(item.chances),
            without_sheet=None,
        )


class StateMunicipalityListResponse(ApiModel):
    items: list[StateMunicipalityOut]
