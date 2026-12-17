"""Arquivo de publicação → estado, distribuidoras e cidades sem ficha, com as conferências que
ligam as partes do arquivo (D-054). Um arquivo incoerente levanta `ValueError` e não substitui o
anterior."""

from collections.abc import Iterable, Mapping

from luzometro_api.domain.distributors import Distributor, DistributorRef, HorizonNotes, Note
from luzometro_api.domain.states import IBGE_PREFIXES, StateInfo
from luzometro_api.domain.without_sheet import MunicipalityWithoutSheet, WithoutSheetReason
from luzometro_api.infrastructure.publication.schema_state import (
    DistributorFile,
    NoteFile,
    UfFile,
    WithoutSheetFile,
)

REASONS: Mapping[str, WithoutSheetReason] = {
    "atendida_por_vizinhos": "served_by_neighbors",
    "dados_incompletos": "incomplete_data",
    "sem_registros": "no_records",
}


def state_info(uf: UfFile) -> StateInfo:
    code = uf.sigla.lower()
    if code not in IBGE_PREFIXES:
        raise ValueError(f"estado fora do produto: {uf.sigla}")
    return StateInfo(code=code, abbreviation=uf.sigla, name=uf.nome)


def _notes(items: list[NoteFile]) -> tuple[Note, ...]:
    return tuple(Note(n.criterio, n.valor, n.limite) for n in items)


def distributors(items: list[DistributorFile]) -> tuple[Distributor, ...]:
    found = tuple(
        Distributor(d.codigo, d.nome, HorizonNotes(_notes(d.notas.semana), _notes(d.notas.mes)))
        for d in items
    )
    if len({d.code for d in found}) != len(found):
        raise ValueError("distribuidora repetida no catálogo")
    return found


def refs(catalog: Mapping[str, Distributor], codes: Iterable[str]) -> tuple[DistributorRef, ...]:
    try:
        return tuple(catalog[code].ref for code in codes)
    except KeyError as exc:
        raise ValueError(f"distribuidora fora do catálogo: {exc.args[0]}") from exc


def without_sheet(
    item: WithoutSheetFile, catalog: Mapping[str, Distributor]
) -> MunicipalityWithoutSheet:
    return MunicipalityWithoutSheet(
        item.codigo, item.nome, refs(catalog, item.distribuidoras), REASONS[item.motivo]
    )


def check_codes(state: StateInfo, codes: list[str]) -> None:
    """Todo município do arquivo é do estado do arquivo e aparece uma vez só (com ou sem ficha)."""
    prefix = IBGE_PREFIXES[state.code]
    if any(not code.startswith(prefix) for code in codes):
        raise ValueError(f"município fora de {state.abbreviation} no arquivo")
    if len(set(codes)) != len(codes):
        raise ValueError("município repetido no arquivo")
