"""Série ao longo dos anos e caráter das interrupções na resposta da página da distribuidora."""

from datetime import date

from pydantic import Field

from luzometro_api.presentation.schemas.base import ApiModel


class ExclusionSharesOut(ApiModel):
    not_excluded: float
    critical_day: float
    emergency: float
    external_origin: float
    other: float


class YearPointOut(ApiModel):
    year: int
    hours: float | None
    interruptions: float | None
    missing_months: list[date]
    worst_days_share: float | None
    exclusions: ExclusionSharesOut | None


class PeriodValuesOut(ApiModel):
    hours: float | None
    interruptions: float | None
    exclusions: ExclusionSharesOut | None


class RecentComparisonOut(ApiModel):
    year: int
    label: str
    months_out: list[int]  # números dos meses (1 a 12)
    current: PeriodValuesOut
    previous_year: int
    previous: PeriodValuesOut


class DistributorSeriesOut(ApiModel):
    years: list[YearPointOut]
    recent: RecentComparisonOut | None


class DurationProfileOut(ApiModel):
    median_minutes: int
    # nome explícito: o gerador de camelCase escreveria `shareOver4H`
    share_over_4h: float = Field(alias="shareOver4h")
    share_over_24h: float = Field(alias="shareOver24h")


class WorstDayOut(ApiModel):
    day: date
    share: float


class WorstDaysOut(ApiModel):
    share: float
    days: list[WorstDayOut]


class DistributorCharacterOut(ApiModel):
    period_label: str
    duration: DurationProfileOut | None
    worst_days: WorstDaysOut | None
    planned_share: float | None
    start_hour_shares: list[float] | None  # 24 parcelas, da 0h às 23h
