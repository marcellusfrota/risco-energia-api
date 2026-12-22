"""Série ao longo dos anos e caráter das interrupções de uma distribuidora (D-056).

Um valor `None` é um número que os dados não permitem calcular (ano sem dado, período curto
demais). Parcelas vão de 0 a 1.
"""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ExclusionShares:
    """Parcela das horas de cada tipo de expurgo da regulação; somam 1."""

    not_excluded: float
    critical_day: float
    emergency: float
    external_origin: float
    other: float


@dataclass(frozen=True)
class YearPoint:
    year: int
    hours: float | None
    interruptions: float | None
    missing_months: tuple[date, ...]  # primeiro dia de cada mês sem dado no ano
    worst_days_share: float | None
    exclusions: ExclusionShares | None


@dataclass(frozen=True)
class PeriodValues:
    hours: float | None
    interruptions: float | None
    exclusions: ExclusionShares | None


@dataclass(frozen=True)
class RecentComparison:
    """O ano corrente até o último mês com dado, contra o mesmo período do ano anterior."""

    year: int
    label: str
    months_out: tuple[int, ...]  # números dos meses (1 a 12) fora da comparação
    current: PeriodValues
    previous_year: int
    previous: PeriodValues


@dataclass(frozen=True)
class DistributorSeries:
    years: tuple[YearPoint, ...]
    recent: RecentComparison | None


@dataclass(frozen=True)
class DurationProfile:
    median_minutes: int
    share_over_4h: float
    share_over_24h: float


@dataclass(frozen=True)
class WorstDay:
    day: date
    share: float


@dataclass(frozen=True)
class WorstDays:
    share: float  # parcela das horas-consumidor não programadas do período nesses dias
    days: tuple[WorstDay, ...]


@dataclass(frozen=True)
class DistributorCharacter:
    period_label: str
    duration: DurationProfile | None
    worst_days: WorstDays | None
    planned_share: float | None
    start_hour_shares: tuple[float, ...] | None  # 24 parcelas, da 0h às 23h
