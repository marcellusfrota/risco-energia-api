"""Resposta de /v1/state."""

from luzometro_api.presentation.schemas.base import ApiModel
from luzometro_api.presentation.schemas.common import ChancesOut, HighlightsOut, SeasonEntryOut


class RankedMunicipalityOut(ApiModel):
    code: str
    name: str
    hours: float | None


class StateResponse(ApiModel):
    municipality_count: int
    circuit_count: int
    customers: int
    hours: float | None
    interruptions: float | None
    median_municipality_hours: float | None
    chances: ChancesOut
    month_shares: list[float]
    cause_shares: list[float]
    fewest_hours: list[RankedMunicipalityOut]
    most_hours: list[RankedMunicipalityOut]
    season: SeasonEntryOut | None
    highlights: HighlightsOut
