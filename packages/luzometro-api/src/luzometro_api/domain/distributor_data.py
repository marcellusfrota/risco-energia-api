"""Qualidade dos dados abertos e conferência do modelo na página de uma distribuidora (D-056)."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class YearQuality:
    """Linhas do arquivo de um ano: lidas = quase-duplicadas + sem circuito único + mantidas."""

    year: int
    read: int
    near_duplicates: int
    without_single_circuit: int
    kept: int
    causes_without_group: int | None
    repeated_codes: int | None


@dataclass(frozen=True)
class MunicipalityAccuracy:
    year: int
    hits: int
    total: int


@dataclass(frozen=True)
class DataQuality:
    data_until: date
    snapshot: date | None  # data do retrato da BDGD
    last_published_month: str | None  # "AAAA-MM"
    delay_days: int | None
    missing_months: tuple[date, ...]
    by_year: tuple[YearQuality, ...]
    municipality_accuracy: MunicipalityAccuracy | None


@dataclass(frozen=True)
class Criterion:
    criterion: str
    value: float
    limit: float
    within: bool


@dataclass(frozen=True)
class HorizonModel:
    model: str
    criteria: tuple[Criterion, ...]


@dataclass(frozen=True)
class ModelCheck:
    week: HorizonModel
    month: HorizonModel
