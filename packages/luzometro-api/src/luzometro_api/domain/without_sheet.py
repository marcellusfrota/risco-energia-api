"""Cidade sem ficha própria (D-054): aparece na busca e no mapa, com o motivo."""

from dataclasses import dataclass
from typing import Literal

from luzometro_api.domain.distributors import DistributorRef

# served_by_neighbors: passa no teste da D-049, mas é atendida por circuitos de cidades vizinhas;
# incomplete_data: parte dos registros não pôde ser ligada a um circuito (não passa no teste);
# no_records: o arquivo de interrupções do ano não tem nenhum registro da cidade.
WithoutSheetReason = Literal["served_by_neighbors", "incomplete_data", "no_records"]


@dataclass(frozen=True)
class MunicipalityWithoutSheet:
    code: str
    name: str
    distributors: tuple[DistributorRef, ...]  # vazia quando não há registros
    reason: WithoutSheetReason
