"""Visão do estado do Ceará (área de concessão)."""

from dataclasses import dataclass

from luzometro_api.domain.forecast import Chances
from luzometro_api.domain.municipality import Highlights
from luzometro_api.domain.season import SeasonEntry


@dataclass(frozen=True)
class RankedMunicipality:
    code: str
    name: str
    hours: float | None


@dataclass(frozen=True)
class StateOverview:
    municipality_count: int
    circuit_count: int
    customers: int
    hours: float | None
    interruptions: float | None
    median_municipality_hours: float | None
    chances: Chances
    month_shares: tuple[float, ...]
    cause_shares: tuple[float, ...]
    fewest_hours: tuple[RankedMunicipality, ...]
    most_hours: tuple[RankedMunicipality, ...]
    season: SeasonEntry | None
    highlights: Highlights
