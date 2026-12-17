"""Arquivo de publicação → entidades do estado, dos municípios e dos circuitos."""

from collections.abc import Mapping

from luzometro_api.domain.distributors import Distributor
from luzometro_api.domain.forecast import Chances
from luzometro_api.domain.municipality import Circuit, Highlights, Municipality
from luzometro_api.domain.season import ScenarioRange, SeasonEntry
from luzometro_api.domain.state import RankedMunicipality, StateOverview
from luzometro_api.infrastructure.publication.mapper_state import refs
from luzometro_api.infrastructure.publication.schema_regions import (
    BriefFile,
    CircuitFile,
    HighlightsFile,
    MunicipalityFile,
    SeasonEntryFile,
    StateFile,
)


def season_entry(entry: SeasonEntryFile | None) -> SeasonEntry | None:
    if entry is None:
        return None
    scenarios = (
        {k: ScenarioRange(*values) for k, values in entry.cenarios.items()}
        if entry.cenarios is not None
        else None
    )
    return SeasonEntry(entry.media, entry.minimo, entry.maximo, scenarios, entry.faixa_el_nino)


def highlights(item: HighlightsFile) -> Highlights:
    return Highlights(item.mes_pico, item.frac_quadra_chuvosa, item.causa_principal)


def circuit(item: CircuitFile) -> Circuit:
    # Privacidade (LGPD): circuito oculto sai só com o código, mesmo que o arquivo traga mais.
    if item.oculto:
        return Circuit.hidden_circuit(item.codigo)
    return Circuit(
        code=item.codigo,
        hidden=False,
        customers=item.uc,
        hours=item.horas,
        interruptions=item.interrupcoes,
        relevant_days=item.dias_relevantes,
        chances=Chances(item.chance_semana, item.chance_mes),
    )


def municipality(
    item: MunicipalityFile, state: str, catalog: Mapping[str, Distributor]
) -> Municipality:
    return Municipality(
        code=item.codigo,
        name=item.nome,
        circuit_count=item.circuitos,
        customers=item.uc,
        hours=item.horas,
        interruptions=item.interrupcoes,
        position=item.posicao,
        chances=Chances(item.chance_semana, item.chance_mes),
        month_shares=tuple(item.meses),
        cause_shares=tuple(item.causas),
        circuits=tuple(circuit(c) for c in item.lista_circuitos),
        season=season_entry(item.quadra),
        highlights=highlights(item),
        state=state,
        distributors=refs(catalog, item.distribuidoras),
    )


def _ranked(items: list[BriefFile]) -> tuple[RankedMunicipality, ...]:
    return tuple(RankedMunicipality(b.codigo, b.nome, b.horas) for b in items)


def state(item: StateFile) -> StateOverview:
    return StateOverview(
        municipality_count=item.municipios,
        circuit_count=item.circuitos,
        customers=item.uc,
        hours=item.horas,
        interruptions=item.interrupcoes,
        median_municipality_hours=item.horas_mediana_municipios,
        chances=Chances(item.chance_semana, item.chance_mes),
        month_shares=tuple(item.meses),
        cause_shares=tuple(item.causas),
        fewest_hours=_ranked(item.menos_horas),
        most_hours=_ranked(item.mais_horas),
        season=season_entry(item.quadra),
        highlights=highlights(item),
    )
