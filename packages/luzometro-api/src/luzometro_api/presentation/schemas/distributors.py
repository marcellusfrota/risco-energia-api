"""Resposta de /v1/states/{uf}/distributors: nome e tamanho de cada distribuidora, sem números
de desempenho, para a lista não virar ranking (D-056)."""

from datetime import date

from luzometro_api.presentation.schemas.base import ApiModel


class DistributorSummaryOut(ApiModel):
    code: str
    name: str
    customers: int
    circuits: int
    municipalities_with_sheet: int
    municipalities_without_sheet: int


class DistributorListResponse(ApiModel):
    data_until: date
    items: list[DistributorSummaryOut]
