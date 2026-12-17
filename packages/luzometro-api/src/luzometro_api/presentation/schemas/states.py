"""Resposta de /v1/states."""

from datetime import date

from luzometro_api.presentation.schemas.base import ApiModel


class StateSummaryOut(ApiModel):
    code: str
    abbreviation: str
    name: str
    municipality_count: int
    data_until: date


class StateListResponse(ApiModel):
    items: list[StateSummaryOut]
