"""Partes comuns ao estado e aos municípios."""

from luzometro_api.presentation.schemas.base import ApiModel


class ChancesOut(ApiModel):
    week: float | None
    month: float | None


class ScenarioRangeOut(ApiModel):
    central: float | None
    low: float | None
    high: float | None


class SeasonEntryOut(ApiModel):
    mean: float | None
    minimum: float | None
    maximum: float | None
    scenarios: dict[str, ScenarioRangeOut] | None
    el_nino_range: tuple[float | None, float | None] | None


class HighlightsOut(ApiModel):
    peak_month: int | None
    rainy_season_share: float | None  # nula em SP
    main_cause: int | None


class DistributorRefOut(ApiModel):
    code: str
    name: str
