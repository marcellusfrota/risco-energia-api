"""Respostas de /v1/municipalities e /v1/municipalities/{code}."""

from luzometro_api.presentation.schemas.base import ApiModel
from luzometro_api.presentation.schemas.common import (
    ChancesOut,
    DistributorRefOut,
    HighlightsOut,
    SeasonEntryOut,
)


class CircuitOut(ApiModel):
    """Circuito oculto (`hidden`): só o código, todos os indicadores nulos (LGPD)."""

    code: str
    hidden: bool
    customers: int | None
    hours: float | None
    interruptions: float | None
    relevant_days: int | None
    chances: ChancesOut


class MunicipalitySummaryOut(ApiModel):
    code: str
    name: str
    customers: int
    hours: float | None
    position: int
    chances: ChancesOut


class MunicipalityListResponse(ApiModel):
    items: list[MunicipalitySummaryOut]


class MunicipalityResponse(ApiModel):
    code: str
    name: str
    circuit_count: int
    customers: int
    hours: float | None
    interruptions: float | None
    position: int
    chances: ChancesOut
    month_shares: list[float]
    cause_shares: list[float]
    circuits: list[CircuitOut]
    season: SeasonEntryOut | None
    highlights: HighlightsOut
    state: str  # sigla em minúsculas (D-054)
    distributors: list[DistributorRefOut]
