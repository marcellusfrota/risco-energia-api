"""Resposta de /v1/states/{uf}/distributors/{code}: a página de uma distribuidora (D-056)."""

from luzometro_api.domain.distributor_page import CityBand
from luzometro_api.domain.without_sheet import WithoutSheetReason
from luzometro_api.presentation.schemas.base import ApiModel
from luzometro_api.presentation.schemas.distributor_data import DataQualityOut, ModelCheckOut
from luzometro_api.presentation.schemas.distributor_series import (
    DistributorCharacterOut,
    DistributorSeriesOut,
)


class DistributorHeaderOut(ApiModel):
    circuits: int
    customers: int
    municipalities_with_sheet: int
    municipalities_without_sheet: int
    divided_municipalities: int


class DistributorCityOut(ApiModel):
    code: str
    name: str
    divided: bool
    hidden: bool  # poucos consumidores: sem horas, razão nem faixa
    hours: float | None
    ratio: float | None
    band: CityBand | None


class DistributorCityWithoutSheetOut(ApiModel):
    code: str
    name: str
    reason: WithoutSheetReason


class DistributorCitiesOut(ApiModel):
    mean_hours: float | None
    with_sheet: list[DistributorCityOut]
    without_sheet: list[DistributorCityWithoutSheetOut]


class DistributorPageResponse(ApiModel):
    code: str
    name: str
    header: DistributorHeaderOut
    series: DistributorSeriesOut
    character: DistributorCharacterOut
    cities: DistributorCitiesOut
    data_quality: DataQualityOut
    model: ModelCheckOut
