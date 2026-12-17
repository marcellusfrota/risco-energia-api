"""Metadados da publicação: datas de referência, calibração, cobertura e limitações
(SPECS §7: as respostas de risco vêm acompanhadas dessas informações)."""

from dataclasses import dataclass
from datetime import date

from luzometro_api.domain.distributors import Distributor
from luzometro_api.domain.season import SeasonOutlook
from luzometro_api.domain.states import StateInfo

# Mesmo texto da resposta a "Isso é oficial?" no Luzômetro v1.
NOTICE = (
    "São estimativas de um projeto independente de pesquisa, feitas com dados públicos, sem "
    "relação com a distribuidora nem com a ANEEL. Se a luz faltou agora, use os canais de "
    "atendimento da distribuidora."
)
_NOTICE_PLURAL = (
    "São estimativas de um projeto independente de pesquisa, feitas com dados públicos, sem "
    "relação com as distribuidoras nem com a ANEEL. Se a luz faltou agora, use os canais de "
    "atendimento da sua distribuidora."
)


def notice_for(distributor_count: int) -> str:
    """Aviso das respostas, no número das distribuidoras do estado: com uma só (o Ceará), o
    texto da v1, igual nas rotas antigas; com várias (São Paulo tem 7), no plural."""
    return NOTICE if distributor_count == 1 else _NOTICE_PLURAL


@dataclass(frozen=True)
class Calibration:
    """Teste final: chance média prevista e frequência observada no mesmo período."""

    predicted: float
    observed: float


@dataclass(frozen=True)
class FinalTest:
    label: str
    week: Calibration
    month: Calibration


@dataclass(frozen=True)
class ForecastCalendar:
    today: date
    today_label: str
    week_start: date
    week_label: str
    month_start: date
    month_label: str
    data_until: date
    data_until_label: str
    fit_until_label: str
    final_test: FinalTest | None


@dataclass(frozen=True)
class SheetPeriod:
    """Período da ficha: os meses completos mais recentes (D-054). `withheld_label`: meses já
    publicados que a ficha ainda não mostra; `excluded_months`: meses sem dado de alguma
    distribuidora, fora do período e das contas (D-051)."""

    start: date
    end_exclusive: date
    label: str
    withheld_label: str | None
    months: int  # meses dentro do período (12 quando nenhum fica fora)
    excluded_months: tuple[date, ...]  # primeiro dia de cada mês fora
    excluded_label: str | None


@dataclass(frozen=True)
class MonthProfile:
    years: int
    label: str


@dataclass(frozen=True)
class CauseText:
    key: str  # grupo de causa da ANEEL
    name: str
    examples: str
    origin: str


@dataclass(frozen=True)
class Coverage:
    municipalities: int
    circuits: int
    customers: int
    min_customers_per_circuit: int


@dataclass(frozen=True)
class Meta:
    generated_label: str
    forecast: ForecastCalendar
    sheet: SheetPeriod
    month_profile: MonthProfile
    causes: tuple[CauseText, ...]
    coverage: Coverage
    season: SeasonOutlook | None  # só no Ceará
    state: StateInfo
    distributors: tuple[Distributor, ...]

    @property
    def notice(self) -> str:
        return notice_for(len(self.distributors))
