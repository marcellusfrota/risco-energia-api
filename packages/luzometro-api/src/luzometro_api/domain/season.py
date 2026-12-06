"""Perspectiva da próxima quadra chuvosa (fevereiro a maio): cenários de El Niño."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class ScenarioRange:
    """Horas sem energia por consumidor na quadra: valor central e faixa (p10 a p90)."""

    central: float | None
    low: float | None
    high: float | None


@dataclass(frozen=True)
class SeasonEntry:
    """Perspectiva de uma ficha (estado ou município). Sem `scenarios` quando a validação
    reprovou o uso do clima: aí só o histórico aparece."""

    mean: float | None
    minimum: float | None
    maximum: float | None
    scenarios: Mapping[str, ScenarioRange] | None
    el_nino_range: tuple[float | None, float | None] | None


@dataclass(frozen=True)
class Mechanism:
    name: str
    change: float | None  # variação relativa estimada no cenário


@dataclass(frozen=True)
class SeasonScenario:
    id: str
    name: str
    rain: float | None
    temperature: float | None
    extrapolation: bool
    mechanisms: tuple[Mechanism, ...]


@dataclass(frozen=True)
class SeasonOutlook:
    """Textos e cenários iguais para todas as fichas."""

    year: int
    reference_years: tuple[int, int]
    use_climate: bool
    el_nino_seasons: int
    first_el_nino_year: int
    reference_rain_range: tuple[float | None, float | None]
    scenarios: tuple[SeasonScenario, ...]
