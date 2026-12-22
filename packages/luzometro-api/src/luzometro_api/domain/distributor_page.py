"""Página de uma distribuidora e o resumo dela na listagem do estado (D-056).

A listagem não leva horas nem outro número de desempenho, para não virar ranking (desenho da
Fase 3, §6.1).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from luzometro_api.domain.distributor_data import DataQuality, ModelCheck
from luzometro_api.domain.distributor_series import DistributorCharacter, DistributorSeries
from luzometro_api.domain.municipality import name_sort_key
from luzometro_api.domain.without_sheet import WithoutSheetReason

CityBand = Literal["below", "near", "above"]


@dataclass(frozen=True)
class DistributorHeader:
    circuits: int
    customers: int
    municipalities_with_sheet: int
    municipalities_without_sheet: int
    divided_municipalities: int


@dataclass(frozen=True)
class DistributorCity:
    """Cidade com ficha. A oculta (poucos consumidores) não mostra horas, razão nem faixa."""

    code: str
    name: str
    divided: bool  # atendida por mais de uma distribuidora
    hidden: bool
    hours: float | None
    ratio: float | None  # horas da cidade ÷ média da distribuidora
    band: CityBand | None


@dataclass(frozen=True)
class DistributorCityWithoutSheet:
    code: str
    name: str
    reason: WithoutSheetReason


@dataclass(frozen=True)
class DistributorCities:
    mean_hours: float | None  # média ponderada pelos consumidores
    with_sheet: tuple[DistributorCity, ...]
    without_sheet: tuple[DistributorCityWithoutSheet, ...]


@dataclass(frozen=True)
class DistributorPage:
    code: str
    name: str
    header: DistributorHeader
    series: DistributorSeries
    character: DistributorCharacter
    cities: DistributorCities
    data_quality: DataQuality
    model: ModelCheck


@dataclass(frozen=True)
class DistributorSummary:
    code: str
    name: str
    customers: int
    circuits: int
    municipalities_with_sheet: int
    municipalities_without_sheet: int


def summary(page: DistributorPage) -> DistributorSummary:
    h = page.header
    return DistributorSummary(
        page.code,
        page.name,
        h.customers,
        h.circuits,
        h.municipalities_with_sheet,
        h.municipalities_without_sheet,
    )


def by_name[T: (DistributorCity, DistributorCityWithoutSheet, DistributorSummary)](
    items: Iterable[T],
) -> tuple[T, ...]:
    """Ordem alfabética sem acento e sem caixa; nomes iguais seguem o código."""
    return tuple(sorted(items, key=lambda item: (name_sort_key(item.name), item.code)))
