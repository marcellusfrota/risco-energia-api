"""Qualidade dos dados e conferência do modelo na resposta da página da distribuidora."""

from datetime import date

from luzometro_api.presentation.schemas.base import ApiModel


class YearQualityOut(ApiModel):
    year: int
    read: int
    near_duplicates: int
    without_single_circuit: int
    kept: int
    causes_without_group: int | None
    repeated_codes: int | None


class MunicipalityAccuracyOut(ApiModel):
    year: int
    hits: int
    total: int


class DataQualityOut(ApiModel):
    data_until: date
    snapshot: date | None
    last_published_month: str | None
    delay_days: int | None
    missing_months: list[date]
    by_year: list[YearQualityOut]
    municipality_accuracy: MunicipalityAccuracyOut | None


class CriterionOut(ApiModel):
    criterion: str
    value: float
    limit: float
    within: bool


class HorizonModelOut(ApiModel):
    model: str
    criteria: list[CriterionOut]


class ModelCheckOut(ApiModel):
    week: HorizonModelOut
    month: HorizonModelOut
