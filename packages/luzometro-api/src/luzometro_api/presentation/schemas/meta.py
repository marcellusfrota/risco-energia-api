"""Resposta de /v1/meta."""

from datetime import date

from luzometro_api.presentation.schemas.base import ApiModel


class CalibrationOut(ApiModel):
    predicted: float
    observed: float


class FinalTestOut(ApiModel):
    label: str
    week: CalibrationOut
    month: CalibrationOut


class ForecastCalendarOut(ApiModel):
    today: date
    today_label: str
    week_start: date
    week_label: str
    month_start: date
    month_label: str
    data_until: date
    data_until_label: str
    fit_until_label: str
    final_test: FinalTestOut | None


class SheetPeriodOut(ApiModel):
    start: date
    end_exclusive: date
    label: str
    withheld_label: str | None


class MonthProfileOut(ApiModel):
    years: int
    label: str


class CauseTextOut(ApiModel):
    key: str
    name: str
    examples: str
    origin: str


class CoverageOut(ApiModel):
    municipalities: int
    circuits: int
    customers: int
    min_customers_per_circuit: int


class MechanismOut(ApiModel):
    name: str
    change: float | None


class SeasonScenarioOut(ApiModel):
    id: str
    name: str
    rain: float | None
    temperature: float | None
    extrapolation: bool
    mechanisms: list[MechanismOut]


class SeasonOutlookOut(ApiModel):
    year: int
    reference_years: tuple[int, int]
    use_climate: bool
    el_nino_seasons: int
    first_el_nino_year: int
    reference_rain_range: tuple[float | None, float | None]
    scenarios: list[SeasonScenarioOut]


class MetaResponse(ApiModel):
    generated_label: str
    notice: str
    forecast: ForecastCalendarOut
    sheet: SheetPeriodOut
    month_profile: MonthProfileOut
    causes: list[CauseTextOut]
    coverage: CoverageOut
    season: SeasonOutlookOut | None
