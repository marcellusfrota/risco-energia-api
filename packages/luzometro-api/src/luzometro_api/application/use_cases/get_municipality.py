"""Ficha completa de um município, lida do arquivo do estado dele (prefixo do IBGE, D-054)."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.application.state_snapshot import read_state
from luzometro_api.domain.errors import (
    InvalidMunicipalityCodeError,
    MunicipalityNotFoundError,
    MunicipalityWithoutSheetError,
)
from luzometro_api.domain.municipality import Municipality, is_municipality_code
from luzometro_api.domain.states import state_of_municipality


class GetMunicipality:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self, code: str) -> Versioned[Municipality]:
        if not is_municipality_code(code):
            raise InvalidMunicipalityCodeError()
        state = state_of_municipality(code)
        if state is None:
            raise MunicipalityNotFoundError()
        snapshot = read_state(self._readers, state)
        municipality = snapshot.find_municipality(code)
        if municipality is not None:
            return Versioned(municipality, snapshot.version)
        if snapshot.find_without_sheet(code) is not None:
            raise MunicipalityWithoutSheetError()
        raise MunicipalityNotFoundError()
